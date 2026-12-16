import re
import tomllib
from pathlib import Path

PROFILE = tomllib.loads(
    Path(__file__).with_name("profile.toml").read_text(encoding="utf8")
)
IE = r'industrial[\s-]+(?:(?:and|&)\s+(?:management|systems)\s+)?engineering|industrial\s+(?:engineering|eng\.?)\b|industrial\s+(?:&|and)\s+management\s+eng\.?\b|הנדסת\s+תעשיי?ה\s+וניהול|הנדסת\s+תעשי+ה|תעשי+ה\s+ו?ניהול|הנדסת תו["״׳\x27]?נ|תעו["״׳\x27]?נ|תו["״]נ\b'
NUM = r"(?<![\d.])(\d+(?:\.\d+)?)\+?(?:\s*(?:-|to|or|עד|או)\s*(\d+(?:\.\d+)?))?"
DAYS = (
    NUM
    + r"\s*(?:full\s+|working\s+|work\s+)?(?:days?|ימים|ימי עבודה|יום)(?:\s+(?:עבודה|מלאים))?\s*(?:(?:per|a|each|/)\s*week|weekly|בשבוע|לשבוע|שבועיים|שבועי)"
)
DURATION = NUM + r"\s*(years?|months?|semesters?|שנים|שנה|חודשים|סמסטרים|סמסטר)\b"
BEFORE = r"(?:יתרת (?:ה?לימודים|לימוד|התואר|לימודים אקדמיים)|יתרה של|יתרת לימוד|נותרו|remaining (?:studies|study|semesters|time)|graduation in)[^.,;\n]{0,32}$"
AFTER = r"^\s*(?:at least |of (?:academic )?(?:studies|study|school|university|degree) |of )?(?:remaining|left|of remaining studies|of studies remaining|to graduation|(?:until|to|till|before|from) graduation|to graduate|לפחות לסיום|לפחות עד לסיום|לסיום|לסוף|לסיום התואר|עד (?:ל?סיום|תום)|לימודים (?:נותרו|נותרים|לפני סיום)|יתרת לימודים)"
WORDS = {
    "one year and a half": "1.5 years",
    "one and a half years": "1.5 years",
    "a year and a half": "1.5 years",
    "שנה וחצי": "1.5 שנה",
    "שנתיים": "2 שנים",
    "יומיים": "2 ימים",
    "פעמיים בשבוע": "2 ימים בשבוע",
    "פעם בשבוע": "1 יום בשבוע",
    "יום אחד": "1 יום",
    "שלושה": "3",
    "ארבעה": "4",
    "חמישה": "5",
    "שני": "2",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "eighteen": "18",
    "twelve": "12",
    "a year": "1 year",
    "שנה אחת": "1 שנה",
}


def normalize(t):
    t = re.sub(r"[–—−־‑‐]", "-", t.lower().replace("½", ".5").replace("1,5", "1.5"))
    t = re.sub(r"\s+", " ", t)
    for word, n in WORDS.items():
        t = re.sub(r"\b" + word + r"\b", n, t)
    t = re.sub(r"(?<!\d )יום (?=בשבוע|עבודה בשבוע)", "1 יום ", t)
    t = re.sub(r"(\d) ימי עבודה (?:מלאים )?בשבוע", r"\1 ימים בשבוע", t)
    t = re.sub(r"(\d) (?:ימי |ימים )?עבודה בשבוע", r"\1 ימים בשבוע", t)
    t = re.sub(r"(?<!\d )\bשנה\b(?!\s*וחצי)", "1 שנה", t)
    t = re.sub(r"\b(\d+)\s+days?\s+(?:a|per)\s+wk\b", r"\1 days per week", t)
    t = re.sub(r"\b(\d+)\s+days?\s+of\s+work\s+per\s+week", r"\1 days per week", t)
    t = re.sub(r"(\d+)\s+ימים\s+לפחות\s+בשבוע", r"\1 ימים בשבוע", t)
    t = re.sub(r"(\d+)\s+ימים\s+בשבוע\s+לפחות", r"\1 ימים בשבוע", t)
    return t


def study(t):
    for m in re.finditer(DURATION, t):
        a, b = t[: m.start()], t[m.end() :]
        if re.search(r"^\s*(?:of )?(?:experience|ניסיון)", b):
            continue
        if not (re.search(BEFORE, a) or re.search(AFTER, b)):
            continue
        unit = m[3]
        factor = (
            6
            if unit.startswith(("semester", "סמסטר"))
            else 1 if unit.startswith(("month", "חודש")) else 12
        )
        preferred = bool(
            re.search(r"(?:preferred|advantage|יתרון|עדיפות)[^.;]{0,24}$", a)
            or re.match(r"[^.;]{0,28}(?:preferred|advantage|יתרון)", b)
        )
        yield float(m[1]) * factor, preferred


def location_name(text):
    text = re.sub(r"""['’‘״׳"\x60]""", "", text.casefold())
    text = re.sub(r"[\W_]+", " ", text).strip()
    return re.sub(r"\b[kq]i?r(?:i|iy|y)ath?\b", "kiryat", text)


def preferred_location(place, aliases):
    place = " " + location_name(place) + " "
    return any(" " + location_name(alias) + " " in place for alias in aliases)


def workload(t):
    # Require employment context so travel, bonuses and grades do not count.
    for m in re.finditer(
        r"(?<![\d.])(\d{1,3})(?:\s*%?\s*(?:-|to|עד)\s*(\d{1,3}))?\s*%", t
    ):
        left, right = t[: m.start()], t[m.end() :]
        if re.match(
            r"\s*(?:travel|remote|bonus|hybrid|onsite|נסיעות|מהבית|בונוס)", right
        ):
            continue
        if re.search(
            r"(?:היקף(?: ה?משרה)?|משרה(?: חלקית)?|חלקיות משרה|fte|employment(?: rate| scope)?|position|workload|part[ -]?time|job scope|working time)\s*[:=(\-]?\s*(?:של |בהיקף )?$",
            left,
        ) or re.match(
            r"\s*(?:משרה|מ?ה?משרה|היקף משרה|position|role|fte|employment|workload|part[ -]?time|of full[ -]?time)",
            right,
        ):
            lo, hi = sorted((int(m[1]), int(m[2] or m[1])))
            if 0 < lo <= hi <= 100:
                return lo, hi
    return None


def needs_review_alert(text, reasons):
    """Keep uncertain roles visible in the report, reserve alerts for plausible schedules."""
    if (
        "Part-time availability unknown" not in reasons
        or "months of study" in reasons
        or "Unparsed study requirement" in reasons
    ):
        return True
    return bool(
        re.search(
            r"\b(?:students?|interns?|internships?|working student|co-op)\b|סטודנט|משרת התמחות|דרוש(?:ה)? מתמחה|משרת אם|משרת הורה",
            text,
            re.I,
        )
    )


def rate(job, p=PROFILE):
    hours = job.get("weekly_hours", 0)
    if hours >= 40:
        return ("Excluded", "Full-time weekly hours")
    title = job["title"].lower()
    raw = title + " " + job["description"].lower()
    t = normalize(raw)
    ie = bool(re.search(IE, raw))
    related = any(
        re.search(r"\b" + re.escape(k) + r"\b", title.replace('"', "״"))
        for k in p["fields"]
    )
    reasons = ["Industrial Engineering mentioned" if ie else "Related title"]

    if not (ie or related):
        return ("Excluded", "No field match")
    pt = re.search(
        r"\bpart[ -]?time\b|משרה חלקית|חצי משרה|משרה בהיקף חלקי|משרה מלאה או חלקית|full[ -]?(?:or|/) ?part[ -]?time",
        t,
    ) and not re.search(r"\b(?:no|not) part[ -]?time|ללא אפשרות למשרה חלקית", t)
    if 0 < hours <= 24:
        pt = True
        reasons.append(f"{hours:g} weekly hours")
    pct = workload(t)
    full = re.search(
        r"full[ -]?time|משרה מלאה", re.sub(r"\d+\s*%\s*of full[ -]?time", "", t)
    )
    if (full and not pt) or (pct and pct[0] == 100):
        return ("Excluded", "Full time")
    review = False
    if pct:
        lo, hi = pct
        label = str(lo) if lo == hi else f"{lo}–{hi}"
        reasons.append(f"{label}% workload")
        pt = True
    days = [
        m
        for m in re.finditer(DAYS, t)
        if not re.search(
            r"from home|remote|in (?:the )?office|מהבית|במשרד",
            t[m.end() : m.end() + 18],
        )
    ]
    if any(float(m[1]) > p["max_days"] for m in re.finditer(DAYS, t)):
        return ("Excluded", "Over weekly limit")
    if days:
        reasons.append(days[0][0])
        if any(float(m[2] or m[1]) > p["max_days"] for m in days):
            review = True
            reasons.append("Confirm three days are enough")
    elif pt and not re.search(r"\d+\s*(?:days?\b|ימי עבודה|ימים|משמרות|shifts?\b)", t):
        reasons.append("Part-time · Weekly days unspecified. Confirm 1–3 days.")
    else:
        review = True
        reasons.append(
            "Confirm weekly schedule" if pt else "Part-time availability unknown"
        )
    if re.search(r"from home|remote|in (?:the )?office|מהבית|במשרד", t) and any(
        re.search(
            r"from home|remote|in (?:the )?office|מהבית|במשרד",
            t[max(0, m.start() - 20) : m.start()],
        )
        for m in days
    ):
        review = True
        reasons.append("Confirm total workdays")
    if pct and pct[1] > p["max_days"] * 20 and not days:
        review = True
        reasons.append("Verify distribution across 1–3 days")
    risk = 1 if pt and not days else 0
    for months, preferred in study(t):
        if months > p["max_study_months"] and not preferred:
            return ("Excluded", f"{months:g} months of study required")
        reasons.append(
            f"{months:g} months of study " + ("preferred" if preferred else "required")
        )
        risk = max(risk, 2 if months >= 18 else 1 if months >= 12 else 0)
    if re.search(
        r"\b(?:[3-9]|[1-9]\d)\+? years? (?:of )?experience|[3-9] שנות ניסיון", t
    ):
        review = True
        reasons.append("Check experience")
    if re.search(
        r"(?:יתרת לימודים|until graduation|till graduation|remaining semesters)", t
    ) and not list(study(t)):
        review = True
        reasons.append("Unparsed study requirement")
    if not preferred_location(job["location"], p["preferred_locations"]):
        review = True
        reasons.append("Check location")
    if re.search(r"\bsenior\b|בכיר|practical engineer|הנדסאי", title) or re.search(
        r"completed (?:degree|bachelor)|בעל.{0,4} תואר|תואר ראשון.{0,32}חובה", raw
    ):
        review = True
        reasons.append("Check eligibility")
    if risk == 2:
        reasons.append("Verify graduation date")
    return (
        "Review" if review else ["Strong", "Potential", "Borderline"][risk],
        " · ".join(reasons),
    )
