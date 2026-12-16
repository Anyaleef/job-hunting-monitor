from unittest import TestCase
from unittest.mock import patch
from collectors import paginated, mobileye, iec, amazon, details, apple_data
from monitor import collect, reminder, scan
from sources import PAGES, MANUAL, SOURCES
import json


class CoverageTests(TestCase):
    def test_directory(self):
        self.assertGreaterEqual(len(PAGES), 32)
        self.assertFalse(set(SOURCES) & set(MANUAL))
        self.assertEqual(set(PAGES), set(SOURCES) | set(MANUAL))
        messages = []
        reminder({}, "2026-12-20", messages.append)
        self.assertEqual(len(messages), 1)
        self.assertLess(len(messages[0]), 4096)
        for key in MANUAL:
            self.assertIn(PAGES[key].replace("&", "&amp;"), messages[0])
        for key in SOURCES:
            self.assertNotIn(PAGES[key], messages[0])

    @patch("collectors.time.sleep")
    def test_pagination(self, _):
        self.assertEqual(len(paginated(lambda offset: (2, [(offset, "role")]))), 2)
        with self.assertRaises(ValueError):
            paginated(lambda offset: (2, [(1, "role")]))

    @patch("collectors.read")
    def test_international_list(self, read):
        row = (
            '<div class="jobItem"><a href="/jobs/title/id"></a><div class="tagItem">{}</div><div class="jobTitle">Analyst</div>'
            + ("Job requirements " * 8)
            + "</div>"
        )
        read.return_value = (
            "2 open positions" + row.format("Haifa") + row.format("Detroit")
        )
        self.assertEqual([j["location"] for j in mobileye()], ["Haifa"])

    @patch("collectors.read")
    def test_iec(self, read):
        read.return_value = (
            '<div class="job_item"><div class="job_item_main_part_title">משרה 12345 סטודנט</div><p class="career_location">מיקום חיפה</p>'
            + ("הנדסת תעשייה וניהול " * 6)
            + "</div>"
        )
        item = next(iec())
        self.assertEqual(item["title"], "סטודנט")
        self.assertTrue(item["url"].endswith("/12345/"))

    @patch("collectors.read")
    def test_amazon_description(self, read):
        read.return_value = json.dumps(
            dict(
                hits=1,
                jobs=[
                    dict(
                        id=7,
                        country_code="ISR",
                        location="Haifa",
                        title="Intern",
                        job_path="/en/jobs/7",
                        description="Job details " * 9,
                        basic_qualifications="Industrial Engineering",
                    )
                ],
            )
        )
        from match import rate

        payload = json.loads(read.return_value)
        row = payload["jobs"][0]
        row.update(
            title="Software Automation Student",
            preferred_qualifications="BSc in Computer Science",
            description="2-3 work days per week. " * 3,
        )
        read.return_value = json.dumps(payload)
        job = next(amazon())
        self.assertIn("Industrial Engineering", job["description"])
        self.assertNotIn("Computer Science", job["degree_text"])
        self.assertEqual(rate(job)[0], "Strong")
        row.update(
            basic_qualifications="BSc student of Computer Science / Computer Engineering / SW Engineering (with at least 3 semesters left before graduation).",
            preferred_qualifications="Industrial Engineering",
        )
        read.return_value = json.dumps(payload)
        self.assertEqual(rate(next(amazon()))[0], "Excluded")

    @patch("collectors.time.sleep")
    def test_partial_results(self, _):
        def reader():
            yield from details(
                [("1", "Analyst", "Haifa", "https://example.org/1")],
                lambda k, u: "2 days per week " * 8,
            )
            raise ValueError()

        state = {}
        report, errors = scan(collect({"employer": reader}), state)
        self.assertIn("1", state["employer"])
        self.assertTrue(errors)

    def test_elbit_missing_fields(self):
        from browser_jobs import elbit_job

        vacancy = elbit_job(
            "19660",
            dict(
                jobTitle="Student",
                area="North",
                description="&lt;p&gt;Industrial Engineering&lt;/p&gt;" * 5,
            ),
        )
        self.assertEqual(vacancy["location"], "North")
        self.assertIn("jid=19660", vacancy["url"])
        self.assertNotIn("<p>", vacancy["description"])
        self.assertIn("failed", elbit_job("1", {}))

    def test_structured_hours_override_incidental_wording(self):
        from match import rate

        row = dict(
            title="Product Engineer",
            location="Haifa",
            description="Full time. Part-time benefits vary.",
            weekly_hours=42,
        )
        self.assertEqual(rate(row)[0], "Excluded")
        row.update(weekly_hours=20, description="Student position")
        self.assertEqual(rate(row)[0], "Potential")
        self.assertIn("20 weekly hours", rate(row)[1])
