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
        self.assertFalse(sent)

    def test_part_time_alert(self):
        sent = []
        feed = {"Test": lambda: [vacancy("Part-time", "Product Analyst")]}
        scan(feed, {}, sent.append)
        self.assertEqual(len(sent), 1)
        self.assertIn("Weekly days unspecified", sent[0])
