from unittest import TestCase
from unittest.mock import patch
from collectors import paginated, mobileye, iec, amazon, details, apple_data
from monitor import collect, reminder, scan
from sources import PAGES, MANUAL, SOURCES, WEEKLY, MONTHLY, PAUSED
import json


class CoverageTests(TestCase):
    def test_directory(self):
        self.assertGreaterEqual(len(PAGES), 32)
        self.assertCountEqual(PAGES.keys(), [*SOURCES, *WEEKLY, *MONTHLY, *PAUSED])
        self.assertEqual(MANUAL, WEEKLY + MONTHLY)
        messages, state = [], {}
        for day in (
            "2026-12-27",
            "2027-01-03",
            "2027-01-03",
            "2027-01-10",
            "2027-02-07",
        ):
            reminder(state, day, messages.append)
        self.assertEqual(len(messages), 4)
        from html import escape

        for index, message in enumerate(messages):
            monthly = index in (1, 3)
            self.assertEqual("Monthly check" in message, monthly)
            expected = WEEKLY + MONTHLY if monthly else WEEKLY
            self.assertLess(len(message), 4096)
            self.assertEqual(message.count("href="), len(expected))
            for key in PAGES:
                self.assertEqual(escape(PAGES[key]) in message, key in expected, key)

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

    @patch("playwright.sync_api.sync_playwright")
    @patch("collectors.read")
    def test_iec_browser_fallback(self, read, playwright):
        from collectors import SourceError
        import subprocess

        read.side_effect = subprocess.CalledProcessError(22, "curl")
        page = (
            playwright.return_value.__enter__.return_value.chromium.launch.return_value.new_page.return_value
        )
        page.goto.return_value.status = 200
        page.content.return_value = (
            '<div class="job_item"><div class="job_item_main_part_title">משרה 12345 סטודנט</div><p class="career_location">מיקום חיפה</p>'
            + ("הנדסת תעשייה וניהול " * 6)
            + "</div>"
        )
        self.assertEqual([j["id"] for j in iec()], ["12345"])
        page.goto.return_value.status = 403
        with self.assertRaisesRegex(SourceError, "HTTP 403"):
            list(iec())
        page.goto.return_value.status = 200
        page.content.return_value = "<html></html>"
        with self.assertRaisesRegex(SourceError, "No IEC job cards"):
            list(iec())

    def test_iec_only_reuses_verified_same_day_cards_on_403(self):
        from monitor import IEC
        from collectors import IECBlocked

        row = dict(
            id="12345",
            title="Analyst",
            location="Haifa",
            description="2 days per week " * 6,
            url="https://careers.iec.co.il/order/12345/",
        )
        state, sent = {}, []

        def refused():
            raise IECBlocked("HTTP 403")

        blocked = {IEC: refused}
        report, errors = scan(blocked, state)
        self.assertFalse(errors)
        self.assertIn("Not scanned (HTTP 403)", report)
        self.assertNotIn("0 checked", report)
        weekly = []
        reminder(state, "2027-01-03", weekly.append)
        self.assertIn(PAGES[IEC], weekly[0])
        self.assertFalse(scan({IEC: lambda: [row]}, state, sent.append)[1])
        self.assertNotIn("_iec_blocked", state)
        reminder(state, "2027-01-10", weekly.append)
        self.assertNotIn(PAGES[IEC], weekly[1])
        state[IEC]["another"] = {"miss": 1}
        report, errors = scan(blocked, state, sent.append)
        self.assertFalse(errors)
        self.assertIn("HTTP 403 on recheck", report)
        self.assertEqual(state[IEC]["another"]["miss"], 1)
        self.assertEqual(len(sent), 1)
        self.assertIn(row["url"], report)
        self.assertTrue(scan({IEC: lambda: []}, state)[1])
        state["_iec_snapshot"]["date"] = "2000-01-01"
        report, errors = scan(blocked, state, sent.append)
        self.assertFalse(errors)
        self.assertIn("Not scanned", report)
        self.assertNotIn(row["url"], report)
        self.assertEqual(state[IEC]["another"]["miss"], 1)
        self.assertEqual(len(sent), 1)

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

    @patch("collectors.time.sleep")
    @patch("collectors.read")
    def test_adama_verified_counts(self, read, sleep):
        from collectors import successfactors, SourceError

        empty = (
            '<input name="locationsearch" value="Israel">'
            "There are currently no open positions matching Israel. "
            "The 0 most recent jobs posted by ADAMA Agricultural Solutions Ltd"
        )
        state = {"ADAMA": {str(i): {"miss": 0} for i in range(13)}}
        feed = {"ADAMA": lambda: successfactors("ADAMA")}
        for html in [
            "",
            empty.replace("Israel", "Spain"),
            empty.replace("0 most", "10 most"),
            empty + '<table><tr class="data-row"></tr></table>',
            "Results 1 - 2 of 2",
        ]:
            read.return_value = html
            with self.assertRaises(SourceError):
                list(successfactors("ADAMA"))
        read.side_effect = [
            'Results 1 - 1 of 1 <table><tr class="data-row"><td class="jobLocation">Haifa</td><td><a class="jobTitle-link" href="/job/0/">Planner</a></td></tr></table>',
            '<div class="jobdescription">' + "2 days per week " * 6 + "</div>",
        ]
        report, errors = scan(collect(feed, state), state)
        self.assertFalse(errors)
        self.assertIn("ADAMA · 1 checked", report)
        read.side_effect = None
        read.return_value = empty
        report, errors = scan(collect(feed, state), state)
        self.assertFalse(errors)
        self.assertIn("ADAMA · 0 checked", report)
        self.assertEqual(state["ADAMA"]["0"]["miss"], 1)
        read.return_value = "<html>Site unavailable</html>"
        self.assertTrue(scan(feed, state)[1])
        self.assertEqual(state["ADAMA"]["0"]["miss"], 1)

    def test_elbit_city_and_region(self):
        from browser_jobs import elbit_job
        from match import rate

        for area, code, city, grade in [
            ("Sharon", "816", "Netanya", "Excluded"),
            ("DataMigration", 966, "Ramat HaSharon", "Excluded"),
            ("North", "524", "Karmiel", "Review"),
            ("Sharon", "1227", "Yokneam", "Strong"),
            ("North", "416", "Haifa", "Strong"),
            ("North", "unknown", "North", "Review"),
        ]:
            row = elbit_job(
                "3",
                dict(
                    jobTitle="Planner",
                    area=area,
                    description="2 days per week " * 6,
                    extendedProperties=[dict(PropertyName="Cities", Value=code)],
                ),
            )
            self.assertEqual(row["location"], city)
            self.assertEqual(rate(row)[0], grade, city)
        row = elbit_job(
            "4",
            dict(
                jobTitle="Planner",
                area="North",
                description="For our site in Netanya, " + "2 days per week " * 6,
            ),
        )
        self.assertEqual(rate(row)[0], "Excluded")

    def test_elbit_consistent_snapshot_and_partial_scan(self):
        from browser_jobs import elbit_rows
        from collectors import SourceError

        first = dict(
            jobId=1,
            jobTitle="Planner",
            area="Haifa",
            description="2 days per week " * 6,
        )
        second = dict(first, jobId=2)
        self.assertEqual(len(list(elbit_rows([[first, second], [first]], 2))), 2)
        self.assertEqual(len(list(elbit_rows([[first, first]], 2))), 1)
        with self.assertRaises(SourceError):
            list(elbit_rows([[first, dict(first, jobTitle="Changed")]], 2))
        feed = {"Elbit Systems": lambda: elbit_rows([[first]], 2)}
        state = {"Elbit Systems": {"2": {"miss": 0}}}
        sent = []
        report, errors = scan(feed, state, sent.append)
        self.assertIn("1 unique, expected 2", errors[0])
        self.assertIn("jid=1", sent[0])
        self.assertEqual(state["Elbit Systems"]["2"]["miss"], 0)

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


class WixTests(TestCase):
    @patch("browser_jobs.wix_locations")
    @patch("browser_jobs.wix_postings")
    def test_wix(self, postings, locations):
        from match import rate

        self.assertIn("Wix", SOURCES)
        self.assertNotIn("Wix", MANUAL)
        self.assertEqual(PAGES["Wix"], "https://careers.wix.com/positions")
        row = dict(
            postingNumber="123",
            _id="REF-123",
            title="Analyst",
            country="Israel",
            isFulltime=False,
            isStudent=True,
            jobDescription="<p>Assist in planning and analysis. 2 days per week.</p>",
            qualifications="BSc in Industrial Engineering.",
        )
        postings.return_value = [dict(row, country="Lithuania"), row]
        locations.return_value = {"123": {"location": {"city": "Haifa"}}}
        (job,) = list(SOURCES["Wix"]())
        self.assertEqual(job["url"], "https://careers.wix.com/position/REF-123")
        self.assertEqual(job["location"], "Haifa")
        self.assertEqual(rate(job)[0], "Strong")
        locations.return_value["123"]["location"]["city"] = "Tel Aviv"
        self.assertEqual(rate(next(SOURCES["Wix"]()))[0], "Excluded")
        row["isRemote"] = True
        self.assertEqual(rate(next(SOURCES["Wix"]()))[0], "Strong")
        row["isFulltime"] = True
        self.assertEqual(rate(next(SOURCES["Wix"]()))[0], "Excluded")
        row["qualifications"] = ""
        self.assertIn("failed", next(SOURCES["Wix"]()))

    @patch("collectors.read")
    def test_wix_country_filter(self, read):
        from browser_jobs import wix_locations
        from collectors import SourceError

        read.return_value = json.dumps(
            {
                "totalFound": 1,
                "content": [
                    {
                        "id": "123",
                        "company": {"identifier": "Wix2"},
                        "location": {"country": "us"},
                    }
                ],
            }
        )
        with self.assertRaises(SourceError):
            wix_locations()
