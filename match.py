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


def fully_remote(job):
    place = job["location"].lower()
    title = job["title"].lower()
    text = " ".join((place, title, job["description"].lower()))
    if re.search(r"\bon[- ]?site\b|במשרד", place):
        return False
    # Remote support and occasional work from home still require a commute.
    if re.search(
        r"\b(?:hybrid|partially remote|on[- ]?site (?:only|required)|not (?:a |an )?(?:fully |100% )?remote|no remote|non[- ]remote)\b"
        r"|(?:\d+|one|two|three) days? (?:per week |a week )?(?:on[- ]?site|in (?:the )?office)"
        r"|היברידי|היברידית|נוכחות חובה|ללא (?:אפשרות ל)?עבודה מ(?:הבית|רחוק)|ימים במשרד|יומיים במשרד|אין אפשרות לעבודה מהבית",
        text,
    ):
        return False
    return bool(
        re.search(r"\bremote\b|עבודה מהבית|עבודה מרחוק", place)
        or re.search(r"(?:^|[-|(, ])remote[ )]*$", title)
        or re.search(
            r"\b(?:fully|100\s*%|completely|entirely)[ -]+(?:remote|work from home)\b"
            r"|\b(?:this (?:role|position) is|work (?:model|arrangement):) remote\b|\bremote[- ]only\b|\b(?:location|work model|work arrangement|workplace type)\s*:\s*remote\b"
            r"|\b(?:work|working) remotely (?:from )?anywhere\b"
            r"|(?:עבודה|משרה) (?:מלאה )?(?:מהבית|מרחוק) (?:בלבד|באופן מלא|לחלוטין)"
            r"|עבודה מלאה מהבית|100\s*% (?:עבודה )?(?:מהבית|מרחוק)|(?:עבודה מהבית|עבודה מרחוק) 100\s*%",
            text,
        )
    )


def location_status(job, profile):
    place = job["location"]
    preferred = profile["preferred_locations"]
    nearby = profile.get("nearby_locations", [])
    manual = profile.get("manual_locations", [])
    distant = profile.get("distant_locations", [])
    regions = profile.get("distant_regions", [])
    # Prefer a concrete local option in multi-office postings. A region alone
    # ("North") must not override an explicit distant city ("North Tel Aviv").
    local = [
        s
        for s in preferred
        if s not in ("North", "Northern Israel", "Northern District", "צפון", "הצפון")
    ]
    if preferred_location(place, local + nearby):
        return "local"
    if fully_remote(job):
        return "remote"
    area = re.sub(r"\b(?:israel|il|isr|ישראל)\b", "", location_name(place)).strip()
    # Some feeds only supply a region, with the actual office in the title.
    if preferred_location(place, manual):
        return "manual"
    if preferred_location(place, distant):
        return "distant"
    title = re.sub(
        r"\bב(?=עכו|כרמיאל|נצרת|תל אביב|באר שבע|חיפה|טירת כרמל)",
        "",
        location_name(job["title"]),
    )
    if preferred_location(title, local + nearby):
        return "local"
    if preferred_location(title, manual):
        return "manual"
    if preferred_location(title, distant) or area in {
        location_name(s) for s in regions
    }:
        return "distant"
    return "local" if preferred_location(place, preferred) else "unknown"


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


# Check the degree clause itself. A team name elsewhere in the ad is not a major.
BACHELOR = (
    r"\b(?:b\.?\s*sc?\b\.?|bachelor(?:['’]?s)?(?: of science)?(?: degree)?)"
    r"|תואר ראשון"
)
MAJOR = (
    r"(?:computer science|[a-z]+ engineering|cs|ee|ece|math(?:ematics)?|physics|"
    r"economics|business administration|data science|information systems|biology|chemistry)\b"
    r"|מדעי המחשב|הנדסת\s+\S+|משפטים|כלכלה|מנהל עסקים|פיזיקה|מתמטיקה|מערכות מידע"
)
GENERAL = (
    r"(?:any |a |an )?(?:(?:technical|quantitative|scientific|relevant|related|engineering|"
    r"stem|similar|equivalent|other|any|academic|science|technology|mathematical)\s*)+"
    r"(?:fields?|disciplines?|subjects?|majors?|degrees?|programs?)?"
    r"|(?:any |all )?(?:fields?|disciplines?|majors?)"
    r"|הנדסה|מדעים|כל תחום|תחום (?:רלוונטי|טכנולוגי|כמותי|הנדסי|מדעי)"
)
IE_MAJOR = rf"(?:{IE}|\bie(?:\s*&\s*m)?\b|industrial (?:and|&) (?:management|systems) engineering|industrial management engineering|\biem\b)"
DEGREE_START = re.compile(
    rf"(?:{BACHELOR})(?:\s+(?:students?|candidate|degree|studies|program))*"
    r"\s*(?:(?:in|of|for|majoring in)\b\s*|[:–-]\s*|ב(?:תחום )?)?"
    r"|\bstudents? (?:of|in)\s+|סטודנט(?:/ית|\.ית|ית|ים)?\s+[לב](?:תואר ראשון ב)?"
)
END_MAJOR = re.compile(
    r"[.;!?•\n|]|\s+[-–—]\s+|\s+\((?=with|at least|\d|minimum)|\s+(?:with|who|from|at least|is |are |and have|"
    r"required|mandatory|must|experience|ability|knowledge|proficiency|currently|"
    r"יתר[הת]|חובה|ניסיון|יכולת|זמינות|עם )\b|\s+\d|\s+(?:working|studying|pursuing|available|to join|looking for)\b"
)


def incompatible_degree(description):
    text = re.sub(r"[ \t]+", " ", description.lower().replace("\xa0", " "))
    text = re.sub(r"\b(?:b\.?\s*sc?\.?)(?=\s|/|$)", "bsc", text)
    # Normalize a field preceding the degree or student label.
    text = re.sub(rf"({IE_MAJOR}|{MAJOR})\s+(?:bsc|students?)\b", r"bsc in \1", text)
    restricted = False
    for marker in DEGREE_START.finditer(text):
        tail = text[marker.end() : marker.end() + 250].strip()
        clause = END_MAJOR.split(tail, 1)[0].strip(" ,:/-()")
        if not clause:
            continue
        if re.search(IE_MAJOR, clause) or re.search(
            r"\bindustrial\s*(?:,|/|or |and ).*engineering", clause
        ):
            return False
        if re.search(
            r"\b(?:preferred|optional|advantage|a plus)\b|יתרון",
            re.split(r"[.;!?•\n]", tail[: len(clause) + 14], 1)[0],
        ) or re.search(
            r"(?:preferred(?: qualifications)?|optional|יתרון)\s*[:–-]?\s*$",
            text[max(0, marker.start() - 32) : marker.start()],
        ):
            continue
        if re.search(
            r"\b(?:or (?:any )?engineering|any (?:field|discipline|major))\b|או כל תחום",
            clause,
        ):
            return False
        alternatives = re.split(r"\s*(?:,|/|\bor\b|\band\b| או )\s*", clause)
        if all(re.fullmatch(GENERAL, part) for part in alternatives if part):
            continue
        if re.match(
            r"(?:their |your |the |a |an )?(?:first|second|third|fourth|final|last|penultimate|[1-9]\w*) (?:year|semester)|שנה |סמסטר |שלב |שנים ",
            clause,
        ):
            continue
        # A named major after "in/of" can be any discipline, including uncommon ones.
        # A bare degree followed by other job text needs stronger evidence.
        explicit = re.search(r"(?:\b(?:in|of)\s+|ב|:\s*)$", marker.group())
        if re.match(MAJOR, clause) or (
            explicit
            and not marker.group().startswith("student")
            and not re.match(
                r"(?:a |an )?(?:recognized |accredited )?(?:university|college|institution)|אוניברסיט|מוסד",
                clause,
            )
        ):
            restricted = True
    return restricted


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
    if incompatible_degree(
        job.get("degree_text") or job["description"]
    ) or incompatible_degree(title):
        return ("Excluded", "Required degree does not include Industrial Engineering")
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
    location = location_status(job, p)
    if location == "distant":
        return ("Excluded", "Outside commute area")
    remote_only = location == "remote" or fully_remote(job)
    days = [
        m
        for m in re.finditer(DAYS, t)
        if remote_only
        or not re.search(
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
    if (
        not remote_only
        and re.search(r"from home|remote|in (?:the )?office|מהבית|במשרד", t)
        and any(
            re.search(
                r"from home|remote|in (?:the )?office|מהבית|במשרד",
                t[max(0, m.start() - 20) : m.start()],
            )
            for m in days
        )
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
    if location == "remote":
        reasons.append("Remote")
    if location == "manual":
        review = True
        reasons.append("Check commute")
    if location == "unknown":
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
