import unittest
from match import rate
from monitor import scan


def vacancy(description, title="Unexpected field"):
    return dict(
        title=title,
        description=description,
        id="42",
        location="Haifa",
        url="https://example.org/job/42",
    )


class TestMatch(unittest.TestCase):
    def test_specific_degree_is_a_gate(self):
        for requirement in [
            "BSc student of Computer Science / Computer Engineering / SW Engineering (with at least 3 semesters left before graduation).",
            "B.Sc. in Computer Science or a related field.",
            "Bachelor’s degree in Electrical Engineering or Physics.",
            "BSc in Architecture.",
            "B.S. in Biology. Collaborate with Industrial Engineering.",
            "סטודנט/ית להנדסת חשמל או למדעי המחשב",
            "תואר ראשון בהנדסת מכונות - חובה",
            "BSc in CS or EE",
        ]:
            with self.subTest(requirement=requirement):
                row = vacancy(
                    requirement + " 2-3 work days per week",
                    "Software Automation Student",
                )
                self.assertEqual(
                    rate(row),
                    (
                        "Excluded",
                        "Required degree does not include Industrial Engineering",
                    ),
                )
                sent = []
                state = {"A": {"42": {"hash": "previous", "sent": True}}}
                report, errors = scan({"A": lambda: [row]}, state, sent.append)
                self.assertFalse(errors)
                self.assertFalse(sent)
                self.assertNotIn(row["url"], report)

    def test_accepted_or_general_degree(self):
        for requirement in [
            "BSc in Computer Science, Electrical Engineering or Industrial Engineering.",
            "B.Sc. in Engineering.",
            "Bachelor's degree in a quantitative field.",
            "BSc student in their third year.",
            "BSc in Engineering or a related field.",
            "BSc in Computer Science preferred.",
            "BSc in CS / IE&M.",
            "BSc in Industrial Engineering and Management.",
            "סטודנט לתואר ראשון בהנדסת חשמל או הנדסת תעשייה וניהול",
            "תואר ראשון בהנדסה",
            "BSc required.",
            "Experience with software engineering.",
        ]:
            with self.subTest(requirement=requirement):
                self.assertNotEqual(
                    rate(vacancy(requirement + " 2 days per week", "Automation"))[0],
                    "Excluded",
                )

    def test_examples(self):
        for text, grade in [
            ("2 days a week", "Strong"),
            ("Remote 2 days a week", "Review"),
            ("2 ימים לפחות בשבוע. יתרת לימודים של שנה וחצי", "Borderline"),
            ("2 days per week, one year and a half remaining", "Borderline"),
            ("part-time", "Potential"),
            ("משרה חלקית", "Potential"),
            ("part-time 4 days per week", "Excluded"),
            ("Part-time, four days a week in the office", "Excluded"),
            ("משרה חלקית 4 ימים בשבוע", "Excluded"),
            ("part-time, 3-4 days a week", "Review"),
            ("Part time 1 day per week", "Strong"),
            ("Part time 3 days per week", "Strong"),
            ("משרת סטודנט", "Review"),
            ("Full-time student role, no part-time option", "Excluded"),
            ("Part-time, 18 months remaining", "Borderline"),
            ("Part-time, 2 years remaining", "Excluded"),
            ("3-4 days a week", "Review"),
            ("4 days a week", "Excluded"),
            ("Full time, 2 days a week remote", "Excluded"),
            ("2-3 days per week. At least one year till graduation", "Potential"),
            ("two days per week. 1.5 years left", "Borderline"),
            ("3 days a week. Three semesters remaining until graduation", "Borderline"),
            ("2 days per week. 2 years of experience", "Strong"),
            ("2 days per week. 4 semesters remaining", "Excluded"),
            ("2 days per week. 24 months left preferred", "Borderline"),
            ("2 days per week. 18 months until graduation", "Borderline"),
            ("יומיים בשבוע. יתרת לימודים של שנה וחצי לפחות", "Borderline"),
            ("שלושה ימים בשבוע. יתרת לימודים של שנה לפחות", "Potential"),
            ("משרה מלאה", "Excluded"),
            ("2-3 ימים בשבוע. יתרת לימודים של שנתיים", "Excluded"),
            ("שלושה ימים בשבוע. יתרת לימודים של 4 סמסטרים", "Excluded"),
            ("יום בשבוע. יתרת לימודים של 3 סמסטרים", "Borderline"),
            ("ארבעה ימים בשבוע", "Excluded"),
            ("3 ימי עבודה בשבוע", "Strong"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(
                    rate(vacancy("B.Sc. in Industrial Engineering. " + text))[0], grade
                )

    def test_field(self):
        self.assertEqual(
            rate(vacancy("סטודנט להנדסת תעשייה וניהול. יומיים בשבוע"))[0], "Strong"
        )
        self.assertEqual(rate(vacancy("2 days a week", "Product Analyst"))[0], "Strong")
        self.assertEqual(rate(vacancy("2 days a week", "ERS Student"))[0], "Excluded")

    def test_history(self):
        state = {}
        sent = []
        row = vacancy("2 days a week", "Product Analyst")
        feeds = {"A": lambda: [row, row], "B": lambda: []}
        for _ in range(2):
            self.assertTrue(scan(feeds, state, sent.append)[1])
        self.assertEqual(len(sent), 1)
        row["description"] = "3 days per week"
        scan(feeds, state, sent.append)
        self.assertEqual(len(sent), 2)
        scan({"A": lambda: []}, state, sent.append)
        self.assertEqual(state["A"]["42"]["miss"], 0)

    def test_retry(self):
        state = {}
        sent = []
        feed = {"source": lambda: [vacancy("3 days per week", "PMO")]}
        scan(feed, state)
        self.assertTrue(scan(feed, state, lambda msg: 1 / 0)[1])
        scan(feed, state, sent.append)
        self.assertEqual(len(sent), 1)

    def test_index_only(self):
        sent = []
        row = vacancy("", "Industrial Engineering")
        row["index_only"] = True
        report, errors = scan({"Flex": lambda: [row]}, {}, sent.append)
        self.assertFalse(errors)
        self.assertIn("eligibility unknown", report)
        self.assertIn("Unverified links · 1", report)
        self.assertIn("Report only", sent[0])

    def test_part_time_alert(self):
        sent = []
        feed = {"Test": lambda: [vacancy("Part-time", "Product Analyst")]}
        scan(feed, {}, sent.append)
        self.assertEqual(len(sent), 1)
        self.assertIn("Weekly days unspecified", sent[0])

    def test_review_routing_and_summary_retry(self):
        from unittest.mock import patch

        rows = [
            dict(vacancy(desc, "Analyst"), id=str(i), url=f"https://example.org/{i}")
            for i, desc in enumerate(
                [
                    "סטודנטית",
                    "Internship",
                    "Industrial Engineering",
                    "3-4 days per week",
                ]
            )
        ]
        feed = {"A": lambda: rows}
        state, sent = {}, []

        def send(msg):
            if "Report only" in msg:
                raise RuntimeError()
            sent.append(msg)

        report, errors = scan(feed, state, send)
        self.assertTrue(errors)
        self.assertIn("Report only · 1", report)
        self.assertIn(rows[2]["url"], report)
        self.assertEqual(len(sent), 1)
        self.assertNotIn(rows[2]["url"], sent[0])
        for i in [0, 1, 3]:
            self.assertIn(rows[i]["url"], sent[0])
        with patch.dict(
            "os.environ", GITHUB_RUN_ID="123", GITHUB_REPOSITORY="test/repo"
        ):
            for _ in range(2):
                self.assertFalse(scan(feed, state, sent.append)[1])
        self.assertEqual(len(sent), 2)
        self.assertIn("New or reopened positions: 1", sent[-1])
        self.assertIn("https://github.com/test/repo/actions/runs/123", sent[-1])
        self.assertNotIn("example.org", sent[-1])

    def test_manual_digest(self):
        state, sent = {}, []
        rows = [
            dict(
                vacancy("student", "Analyst"), id=str(i), url=f"https://example.org/{i}"
            )
            for i in range(2)
        ]
        for _ in range(2):
            scan({"Tower": lambda: rows}, state, sent.append)
        self.assertEqual(len(sent), 1)
        self.assertIn("Manual review · 2", sent[0])
        self.assertIn("<b>1. Manual review", sent[0])
        self.assertIn("<b>2. Manual review", sent[0])
        for row in rows:
            self.assertIn(row["url"], sent[0])

    def test_tower_continues_on_bad_detail(self):
        from unittest.mock import patch
        from sources import tower
        from alerts import failure_message

        listing = (
            '<div class="jobs-results-count">2</div><table class="jobs-table">'
            + "".join(
                f'<tr data-job_id="{i}"><td class="location-cell">Haifa, ISR</td><td><a>Analyst</a></td></tr>'
                for i in [1, 2]
            )
            + "</table>"
        )

        def fake(url):
            if "search-jobs" in url:
                return listing
            if url.endswith("=1"):
                raise ValueError()
            return '<h1 class="cs-job-title">Analyst</h1><div class="sf-job-description">Industrial Engineering. 2 days a week. Student position in manufacturing.</div>'

        sent = []
        with patch("sources.get", fake), patch("sources.time.sleep"):
            report, errors = scan({"Tower": tower}, {}, sent.append)
        self.assertIn("job_id=2", sent[0])
        alert = failure_message("\n".join(errors), "run-link")
        for part in ("1 unchecked", "job_id=1", "run-link"):
            self.assertIn(part, alert)

    def test_unknown_total(self):
        report, errors = scan({"Tower": lambda: []}, {})
        self.assertIn("remaining count unknown", report)
        self.assertIn("search-jobs", report)

    def test_ie_keyword_overrides_title(self):
        for word in (
            "Industrial Eng.",
            "Industrial Engineering",
            "תעשייה וניהול",
            "תעו״נ",
            "תו״נ",
        ):
            self.assertEqual(rate(vacancy(word + " 2 days per week"))[0], "Strong")

    def test_locations(self):
        from match import preferred_location, PROFILE

        for place in [
            "Tirat Ha-Carmel",
            "טירת הכרמל",
            "טירת כרמל",
            "Nesher",
            "Kiryat-Bialik",
            "Qiryat Ata",
            "Kiriat Yam",
            "Kriyat Mozkin",
            "Misgav",
            "Cesarea",
            "MATAM",
            "מת״ם",
            "Yokne’am",
            "Migdal HaEmek, ISR",
            "קרית מוצקין",
            "קריית ים",
        ]:
            self.assertTrue(
                preferred_location(place, PROFILE["preferred_locations"]), place
            )
        for place in ["Sacramento", "Migdal HaSharon", "Tel Aviv"]:
            self.assertFalse(preferred_location(place, PROFILE["preferred_locations"]))

    def test_commute_review_cities(self):
        for city in (
            "Akko",
            "Acre",
            "עכו",
            "Carmiel",
            "Karmiel",
            "כרמיאל",
            "Nazareth",
            "Nazaret",
            "נצרת",
            "Northern District, Akko",
        ):
            row = dict(vacancy("2 days per week", "Analyst"), location=city)
            grade, why = rate(row)
            self.assertEqual(grade, "Review", city)
            self.assertIn("Check commute", why)
            sent = []
            scan({"A": lambda: [row]}, {}, sent.append)
            self.assertIn("Manual review", sent[0])
            self.assertEqual(
                rate(dict(row, description="Fully remote. 2 days per week"))[0],
                "Strong",
            )
            self.assertEqual(rate(dict(row, description="Full time"))[0], "Excluded")
        for city in (
            "Yokneam",
            "יוקנעם",
            "Migdal HaEmek",
            "מגדל העמק",
            "Caesarea",
            "קיסריה",
            "Akko / Haifa",
        ):
            self.assertEqual(
                rate(dict(vacancy("2 days per week", "Analyst"), location=city))[0],
                "Strong",
                city,
            )

    def test_commute_filter(self):
        for place in [
            "IL, Tel Aviv",
            "North Tel Aviv",
            "TLV",
            "תל אביב-יפו",
            "ת״א",
            "Beer-Sheva - Israel",
            "Ber Sheva",
            "Be'er Sheva",
            "באר שבע",
            "ב״ש",
            "Ra’anana",
            "Sharon",
            "שרון",
            "מרכז, השרון",
            "Ramat HaSharon",
            "Jerusalem Area",
            "South",
            "Center",
            "השפלה",
            "IL, Herzliya",
            "Kiryat Gat",
            "Petah Tikva",
        ]:
            with self.subTest(place=place):
                row = dict(
                    vacancy("Industrial Engineering student. 2 days per week"),
                    location=place,
                )
                self.assertEqual(rate(row), ("Excluded", "Outside commute area"))
                sent = []
                report, errors = scan({"A": lambda: [row]}, {}, sent.append)
                self.assertFalse(errors)
                self.assertFalse(sent)
                self.assertNotIn(row["url"], report)

    def test_local_options(self):
        for place in [
            "Haifa",
            "חיפה",
            "Tirat HaCarmel",
            "טירת כרמל",
            "Kiryat Haim",
            "עתלית",
            "IL, Tel Aviv / Haifa",
            "Nesher",
            "Haifa Center",
        ]:
            with self.subTest(place=place):
                self.assertEqual(
                    rate(dict(vacancy("2 days per week", "Planner"), location=place))[
                        0
                    ],
                    "Strong",
                )
        self.assertEqual(
            rate(dict(vacancy("2 days per week", "Planner"), location="Israel"))[0],
            "Review",
        )

    def test_remote_exception(self):
        for place, desc in [
            ("Tel Aviv (Remote)", ""),
            ("באר שבע", "עבודה מהבית בלבד"),
            ("TLV", "Fully remote"),
            ("Beer Sheva", "100% remote"),
            ("Remote - Israel", ""),
        ]:
            with self.subTest(place=place, desc=desc):
                grade, reason = rate(
                    dict(vacancy("2 days per week. " + desc, "Analyst"), location=place)
                )
                self.assertEqual(grade, "Strong")
                self.assertIn("Remote", reason)
        for desc in [
            "Hybrid",
            "Remote support for users",
            "Work from home twice a week",
            "Not fully remote",
            "Hybrid or fully remote with 2 days in the office",
            "עבודה היברידית",
            "Full time. Fully remote",
            "Fully remote. BSc in Computer Science",
            "Fully remote. 4 days per week",
        ]:
            with self.subTest(desc=desc):
                self.assertEqual(
                    rate(
                        dict(
                            vacancy("2 days per week. " + desc, "Analyst"),
                            location="Tel Aviv",
                        )
                    )[0],
                    "Excluded",
                )

    def test_workload(self):
        for body, grade in [
            ("20% position", "Potential"),
            ("40% משרה", "Potential"),
            ("היקף משרה: 50%", "Potential"),
            ("60% FTE", "Potential"),
            ("משרה בהיקף 80%", "Review"),
            ("100% משרה", "Excluded"),
            ("80% position, 3 days/week", "Strong"),
            ("50% position 5 days per week", "Excluded"),
            ("40%-60% employment", "Potential"),
            ("60–80% position", "Review"),
            ("50% of full-time", "Potential"),
            ("50% travel", "Review"),
            ("50% position, 2 years remaining", "Excluded"),
            ("משרה חלקית 50%, יתרת לימודים של שנה וחצי", "Borderline"),
        ]:
            self.assertEqual(rate(vacancy(body, "Analyst"))[0], grade, body)

    def test_reminders(self):
        from monitor import reminder

        sent, state = [], {}
        for date in (
            "2026-12-19",
            "2026-12-20",
            "2026-12-20",
            "2026-12-21",
            "2026-12-27",
        ):
            reminder(state, date, sent.append)
        self.assertEqual(len(sent), 2)
        self.assertIn("career.rafael.co.il/", sent[0])
        self.assertIn("myworkdayjobs.com", sent[0])

    def test_regional_and_remote_locations(self):
        job = vacancy("Part-time", "Planner")
        for loc in ("North", "צפון", "Israel"):
            self.assertEqual(rate(dict(job, location=loc))[0], "Review")
        self.assertEqual(
            rate(dict(job, location="Sharon - Fully Remote"))[0], "Potential"
        )
        self.assertEqual(rate(dict(job, location="Sharon - Hybrid"))[0], "Excluded")

    def test_report_only_is_quiet_after_first_alert(self):
        rows = [dict(vacancy("Schedule unknown", "Analyst"), id="1")]
        feed = {"Tower": lambda: rows}
        messages, state = [], {}
        scan(feed, state, messages.append)
        self.assertIn("Report only", messages[0])
        state["Tower"]["1"]["shown_date"] = "2020-01-01"
        scan(feed, state, messages.append)
        rows[0]["location"] = "Yokneam"
        scan(feed, state, messages.append)
        self.assertEqual(len(messages), 1)
        rows.append(dict(rows[0], id="2"))
        scan(feed, state, messages.append)
        self.assertEqual(len(messages), 2)
        self.assertIn("New or reopened positions: 1", messages[1])

    def test_ranked_messages(self):
        rows = [
            dict(
                vacancy(desc, "Analyst R&D <Ops>"),
                id=str(i),
                url=f"https://example.org/{i}?a=1&b=2",
            )
            for i, desc in enumerate(
                [
                    "Student",
                    "2 days per week, 18 months remaining",
                    "50% position",
                    "Part-time",
                    "2 days per week",
                ]
            )
        ]
        feed = {"Tower": lambda: rows}
        sent, state = [], {}
        scan(feed, state, sent.append)
        self.assertEqual(len(sent), 5)
        for i, emoji in enumerate(["🥰", "😊", "🧐", "🫪", "😶‍🌫️"], 1):
            msg = sent[i - 1]
            self.assertTrue(msg.startswith(emoji))
            self.assertNotIn("/5", msg)
            if i < 5:
                self.assertIn(f"<b>{i}. ", msg)
            else:
                self.assertNotIn("<b>1.", msg)
                self.assertNotIn("1 new", msg)
            self.assertIn("• Related title", msg)
            self.assertIn("R&amp;D &lt;Ops&gt;", msg)
            self.assertIn("a=1&amp;b=2", msg)
        for item in state["Tower"].values():
            item["shown_date"] = "2020-01-01"
        scan(feed, state, sent.append)
        scan(feed, state, sent.append)
        self.assertEqual(len(sent), 10)
        for first, repeat in zip(sent[:5], sent[5:]):
            self.assertEqual(repeat, first + "\n\n🤖 <b>Previously Notified</b>")
            self.assertNotIn("full report", repeat)
        rows[0]["description"] = "2 days a week"
        scan(feed, state, sent.append)
        self.assertEqual(len(sent), 11)
        self.assertTrue(sent[-1].startswith("🥰"))

    def test_reminder_and_failure_styles(self):
        from monitor import reminder
        from alerts import failure_message

        sent = []
        reminder({}, "2026-12-20", sent.append)
        self.assertTrue(sent[0].startswith("<b>👀 Weekly job check reminder</b>"))
        self.assertGreaterEqual(sent[0].count("• "), 2)
        warning = failure_message("Tower & test\nOne unchecked", "https://example.org/")
        self.assertTrue(warning.startswith("🔴 <b>"))
        self.assertIn("• Tower &amp; test\n• One unchecked", warning)

    def test_sequential_without_strong(self):
        rows = [
            dict(vacancy(d, "Analyst"), id=str(i))
            for i, d in enumerate(
                ["3 days a week, 18 months remaining", "part-time", "part-time"]
            )
        ]
        sent = []
        scan({"Tower": lambda: rows}, {}, sent.append)
        self.assertEqual(
            [x.split(" · ")[0] for x in sent],
            ["😊 <b>1. Potential", "😊 <b>2. Potential", "🫪 <b>3. Borderline"],
        )

    def test_sunday_only_and_delivery_retry(self):
        from monitor import reminder

        state, sent = {}, []
        for day in range(14, 20):
            reminder(state, f"2026-12-{day}", sent.append)
        self.assertEqual(sent, [])
        with self.assertRaises(TimeoutError):

            def failed_send(message):
                raise TimeoutError()

            reminder(state, "2026-12-20", failed_send)
        self.assertNotIn("_reminder_date", state)
        reminder(state, "2026-12-20", sent.append)
        reminder(state, "2026-12-20", sent.append)
        self.assertEqual(len(sent), 1)
        self.assertEqual(state["_reminder_date"], "2026-12-20")


class TestLiveRuns(unittest.TestCase):
    def test_daily_failure_groups_only_mark_after_success(self):
        import os
        from unittest.mock import patch, Mock
        from alerts import alert_once

        state, sent = {}, []
        with patch.dict(os.environ, GITHUB_REPOSITORY="test/repo", GITHUB_RUN_ID="123"):
            alerts = [
                "Tower · 3 unchecked",
                "Tower #42 (unreadable) https://example.org/job",
            ]
            with self.assertRaises(TimeoutError):
                alert_once(alerts, state, "2027-01-02", Mock(side_effect=TimeoutError))
            self.assertNotIn("_failure_notices", state)
            alert_once(alerts, state, "2027-01-02", sent.append)
            self.assertIn("Tower #42", sent[0])
            alert_once(["Tower · HTTP rejected"], state, "2027-01-02", sent.append)
            self.assertEqual(len(sent), 1)
            alert_once(alerts + ["IBM · Timeout"], state, "2027-01-02", sent.append)
            self.assertEqual(len(sent), 2)
            self.assertIn("IBM", sent[-1])
            self.assertNotIn("Tower", sent[-1])
            alert_once(alerts, state, "2027-01-03", sent.append)
            self.assertEqual(len(sent), 3)
            alert_once([], state, "2027-01-03", sent.append)
            alert_once(alerts, state, "2027-01-03", sent.append)
            self.assertEqual(len(sent), 4)

    def test_push_is_read_only_and_scheduled_alerts_persist(self):
        from unittest.mock import patch
        import os, json, tempfile, contextlib
        from pathlib import Path
        from monitor import main
        from collectors import SourceError

        def broken():
            raise SourceError("Broken page")

        sources = {
            "Tower": broken,
            "Amazon": lambda: [vacancy("2 days per week", "Planner")],
        }
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), patch.dict(
            os.environ,
            {
                "GITHUB_ACTIONS": "true",
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_OUTPUT": str(Path(tmp) / "out"),
                "GITHUB_STEP_SUMMARY": str(Path(tmp) / "report"),
                "RUNNER_TEMP": tmp,
                "GITHUB_RUN_ID": "42",
                "GITHUB_REPOSITORY": "test/repo",
                "TELEGRAM_BOT_TOKEN": "test",
                "TELEGRAM_CHAT_ID": "test",
            },
        ), patch("monitor.SOURCES", sources), patch("monitor.notify") as send, patch(
            "monitor.time.sleep"
        ), contextlib.redirect_stdout(
            None
        ):
            Path("state.json").write_text("{}")
            self.assertEqual(main(), 1)
            send.assert_not_called()
            self.assertEqual(Path("state.json").read_text(), "{}")
            self.assertFalse(Path("job-errors.txt").exists())
            self.assertIn("Broken page", Path("report").read_text())
            os.environ["GITHUB_EVENT_NAME"] = "schedule"
            self.assertEqual(main(), 1)
            self.assertIn(
                "Tower", json.loads(Path("state.json").read_text())["_failure_notices"]
            )
            self.assertIn("alert_handled=true", Path("out").read_text())
            self.assertTrue(
                any("Planner" in call.args[0] for call in send.call_args_list)
            )
            self.assertEqual(
                sum("Broken page" in call.args[0] for call in send.call_args_list), 1
            )
            send.reset_mock()
            os.environ["GITHUB_EVENT_NAME"] = "workflow_dispatch"
            self.assertEqual(main(), 1)
            send.assert_not_called()
