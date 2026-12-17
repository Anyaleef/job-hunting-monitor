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
    @patch("builtins.print")
    def test_partial_results(self, logged, sleep):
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


class RetryTests(TestCase):
    job = dict(
        id="1",
        title="Analyst",
        location="Haifa",
        url="https://example.org/1",
        description="2 days per week",
    )

    @patch("monitor.time.sleep")
    def test_recover_without_duplicate_notifications(self, sleep):
        from unittest.mock import Mock, call
        from collectors import SourceError

        healthy = Mock(return_value=[dict(self.job, title="Unrelated")])
        reader = Mock(
            side_effect=[
                SourceError("Pagination stalled"),
                [dict(self.job, failed="Missing job details")],
                [self.job],
            ]
        )
        state, sent = {}, []
        with patch("builtins.print") as logged:
            sources = collect({"IBM": reader, "healthy": healthy}, state)
        report, errors = scan(sources, state, sent.append)
        self.assertFalse(errors)
        self.assertEqual(reader.call_count, 3)
        healthy.assert_called_once()
        self.assertEqual(sleep.call_args_list, [call(10), call(30)])
        self.assertIn("Pagination stalled", str(logged.call_args_list))
        self.assertEqual(len(sent), 1)
        self.assertEqual(report.count(self.job["url"]), 1)
        self.assertTrue(state["IBM"]["1"]["sent"])

    @patch("monitor.time.sleep")
    def test_all_attempts_failed(self, sleep):
        from unittest.mock import Mock
        from collectors import SourceError, describe_error
        from alerts import failure_message

        reader = Mock(
            side_effect=SourceError("Could not confirm Israel on IBM results page 1")
        )
        state = {"IBM": {"old": {"miss": 0}}}
        with patch("builtins.print"):
            report, errors = scan(collect({"IBM": reader}, state), state)
        self.assertEqual(reader.call_count, 3)
        self.assertEqual(len(errors), 1)
        message = failure_message("\n".join(errors), "https://example.org/run")
        self.assertIn("after 3 attempts", message)
        self.assertIn("Could not confirm Israel", message)
        self.assertEqual(state["IBM"]["old"]["miss"], 0)
        self.assertNotIn(
            "secret", describe_error(ValueError("https://example.org?secret=1"))
        )

    @patch("monitor.time.sleep")
    def test_best_partial_snapshot(self, sleep):
        from unittest.mock import Mock

        reader = Mock(
            side_effect=[
                [self.job, dict(self.job, id="2", failed="Missing job details")],
                [],
                TimeoutError(),
            ]
        )
        state, sent = {"IBM": {"old": {"miss": 0}}}, []
        with patch("builtins.print"):
            report, errors = scan(collect({"IBM": reader}, state), state, sent.append)
        self.assertEqual(len(sent), 1)
        self.assertIn("1 unchecked", errors[0])
        self.assertIn("Missing job details", errors[1])
        self.assertEqual(state["IBM"]["old"]["miss"], 0)

    @patch("monitor.time.sleep")
    def test_empty_or_incomplete_index(self, sleep):
        from unittest.mock import Mock

        state = {"IBM": {str(i): {"miss": 0} for i in range(3)}}
        reader = Mock(
            side_effect=[[], [self.job], [dict(self.job, id=str(i)) for i in range(3)]]
        )
        with patch("builtins.print"):
            _, errors = scan(collect({"IBM": reader}, state), state)
        self.assertFalse(errors)
        self.assertEqual(reader.call_count, 3)
