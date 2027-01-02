"""Render official public job pages when listings require JavaScript."""

import json
import re
from urllib.parse import urlsplit, parse_qs
from playwright.sync_api import sync_playwright
from employers import PAGES
from collectors import details, SourceError, describe_error, read


def rendered(name):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(12000)
        response = page.goto(PAGES[name], wait_until="domcontentloaded", timeout=30000)
        if response is not None and response.status >= 400:
            raise SourceError(f"Careers page returned HTTP {response.status}")
        selector = {
            "IBM": 'a[href*="JobDetail"]',
            "monday.com": 'a[href*="/careers/"]',
        }[name]
        links = page.locator(selector)
        links.first.wait_for(state="attached")
        page.wait_for_timeout(3200)
        rows = {}
        for page_no in range(1, 46):
            idx = links.evaluate_all("nodes=>nodes.map(n=>[n.href,n.innerText])")
            for url, text in idx:
                path = urlsplit(url)
                if path.hostname not in {
                    "careers.ibm.com",
                    "monday.com",
                }:
                    continue
                lines = [s.strip() for s in text.splitlines() if s.strip()]
                if name == "IBM":
                    if "jobId" not in parse_qs(path.query) or len(lines) < 2:
                        raise SourceError("IBM job card missing its ID or title")
                    k = parse_qs(path.query)["jobId"][0]
                    if not re.search("Israel|, IL", text):
                        raise SourceError(
                            f"Could not confirm Israel on IBM results page {page_no}"
                        )
                    title, loc = lines[1], lines[-1]
                else:
                    if not re.fullmatch(
                        r"/careers/[\da-f-]{36}/?", path.path
                    ) or not re.search("Israel|, IL", text):
                        continue
                    k = path.path.split("/")[2]
                    title, loc = lines[0], lines[-1]
                rows[k] = (k, title, loc, url)
            if name == "IBM":
                btn = page.get_by_role(
                    "button", name=re.compile("^Next page|^Load more", re.I)
                ).first
            else:
                btn = page.locator(
                    f'a.pagination-link[aria-label="Page {page_no+1}"]'
                ).first
            if not btn.is_visible() or not btn.is_enabled():
                break
            btn.click()
            page.wait_for_timeout(1700)
            if links.evaluate_all("nodes=>nodes.map(n=>[n.href,n.innerText])") == idx:
                raise SourceError(f"Next button repeated results on page {page_no}")
        else:
            raise SourceError("Too many pages")
        print("Listing count", name, len(rows), flush=True)
        if not rows:
            raise SourceError("No verified links")
        if name != "IBM":
            pattern = r"Tel-Aviv, IL\s*(\d+) positions"
            m = re.search(pattern, page.locator("body").inner_text())
            if m and int(m[1]) != len(rows):
                raise SourceError("Listing count mismatch")

        def body(key, url):
            from playwright.sync_api import TimeoutError as PageTimeout

            for attempt in range(2):
                try:
                    page.goto(url, wait_until="commit", timeout=22000)
                    page.wait_for_function(
                        """() => document.body && document.body.innerText.length > 850
                           && /qualifications?|requirements?|experience|responsibilit|about the role|your role|what you|skills|apply to this job/i.test(document.body.innerText)""",
                        timeout=16000,
                    )
                    text = page.locator("body").inner_text()
                    if key not in page.url:
                        raise SourceError("Listing redirected")
                    return text
                except PageTimeout:
                    if attempt:
                        raise
                    page.wait_for_timeout(2000)

        yield from details(rows.values(), body)
        browser.close()


def elbit():
    """Read the public job cards delivered by the Elbit careers page."""

    snapshots = []

    def receive(response):
        host = urlsplit(response.url).hostname or ""
        if not (
            host == "elbitsystemscareer.com" or host.endswith(".elbitsystemscareer.com")
        ) or "json" not in response.headers.get("content-type", ""):
            return
        try:
            data = response.json()
        except Exception:
            return
        groups = data.values() if isinstance(data, dict) else [data]
        for rows in groups:
            if (
                isinstance(rows, list)
                and rows
                and isinstance(rows[0], dict)
                and {"jobId", "jobTitle", "requirements", "description"}
                <= rows[0].keys()
            ):
                snapshots.append(rows)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.on("response", receive)
        page.goto(PAGES["Elbit Systems"], wait_until="commit")
        page.get_by_text(re.compile("זיהוי דרישה")).first.wait_for(timeout=25000)
        # Wait for the visible total and a complete JSON response from the
        # same page load. Never combine responses from different revisions.
        total = None
        for _ in range(16):
            match = re.search(
                r"מתוך\s+([\d,]+)\s+משרות", page.locator("body").inner_text()
            )
            if match:
                total = int(match[1].replace(",", ""))
                if total and any(len(rows) == total for rows in snapshots):
                    break
            page.wait_for_timeout(400)
        browser.close()
    if not total or not any(len(rows) == total for rows in snapshots):
        try:
            snapshots.append(
                json.loads(read("https://elbitsystemscareer.com/cron/jobs.json"))
            )
        except Exception:
            if not snapshots:
                raise
    yield from elbit_rows(snapshots, total)


def elbit_rows(snapshots, total):
    best = {}
    complete = False
    for rows in reversed(snapshots):
        if not isinstance(rows, list) or not rows:
            continue
        unique = {}
        valid = True
        for row in rows:
            if not isinstance(row, dict) or not str(row.get("jobId")).isdecimal():
                valid = False
                continue
            key = str(row["jobId"])
            if key in unique and unique[key] != row:
                valid = False
            unique[key] = row
        if valid and total and total in (len(unique), len(rows)):
            best, complete = unique, True
            break
        if len(unique) > len(best):
            best = unique
    for key, row in best.items():
        yield elbit_job(key, row)
    if not complete:
        raise SourceError(
            f"Elbit listing count mismatch or invalid rows ({len(best)} unique, expected {total or 'unknown'})"
        )


# City codes from Elbit's public careers page and site names in its postings.
ELBIT_CITIES = {
    "2191": "Nazareth Illit",
    "416": "Haifa",
    "104": "Kiryat Shmona",
    "524": "Karmiel",
    "106": "Bar Lev",
    "966": "Ramat HaSharon",
    "975": "Ramla",
    "109": "Airport City",
    "816": "Netanya",
    "1137": "Tel Aviv",
    "1203": "Yavne",
    "134": "Beer Sheva",
    "443": "Hatzerim",
    "812": "Nes Ziona",
    "992": "Rehovot",
    "1008": "Rosh Haayin",
    "960": "Raanana",
    "467": "Holon",
    "72": "Arad",
    "149": "Bnei Brak",
    "1050": "Sderot",
    "878": "Ofakim",
    "85": "Ashdod",
    "628": "Lod",
    "935": "Caesarea",
    "7": "Relocation",
    "129": "Tel Hai",
    "964": "Ramat Gan",
    "770": "Modiin",
    "1227": "Yokneam",
    "1228": "Yokneam",
    "868": "Nof HaGalil",
    "799": "Nof HaGalil",
    "952": "Tel Hai / Kiryat Shmona",
    "493": "Jerusalem",
    "447": "Hatzor Airbase",
}


def elbit_location(row, desc):
    codes = [
        code
        for prop in row.get("extendedProperties") or []
        if prop.get("PropertyName") == "Cities"
        for code in re.split(r"[,;|\s]+", str(prop.get("Value")))
    ]
    cities = [ELBIT_CITIES[c] for c in codes if c in ELBIT_CITIES]
    place = str(row.get("locationAddress") or row.get("area") or "Israel").strip()
    if cities:
        if re.search(r"\b(?:remote|hybrid)\b|היברידי|עבודה מהבית", place, re.I):
            cities.append(place)
        return " / ".join(dict.fromkeys(cities))
    if place.casefold() == "datamigration":
        place = str(row.get("area") or "Israel")
        if place.casefold() == "datamigration":
            place = "Israel"
    # Some cards only identify the site in their introductory sentence.
    if place.casefold() in {
        "north",
        "צפון",
        "israel",
        "sharon",
        "שרון",
        "center",
        "מרכז",
    }:
        site = re.search(
            r"\b(?:site in |based in |for our )(Haifa|Yokneam|Karmiel|Netanya|Ramat Hasharon|Tel Aviv|Ramat Gan|Beer Sheva|Holon)\b|\bלאתר (?:החברה|אלביט מערכות) ב(חיפה|יוקנעם|יקנעם|כרמיאל|נתניה|רמת השרון|נוף הגליל|תל אביב|באר שבע|חולון)\b",
            desc[:230],
            re.I,
        )
        if site:
            return site[1] or site[2]
    return place


def elbit_job(key, row):
    from collectors import clean, listing
    from html import unescape

    if not key.isdecimal():
        raise SourceError("Invalid job ID")
    url = "https://elbitsystemscareer.com/job/?jid=" + key
    title = unescape(str(row.get("jobTitle") or ""))
    try:
        desc = " ".join(
            clean(unescape(str(row.get(k) or "")))
            for k in ("employmentType", "description", "requirements", "skills")
        )
        return listing(key, title, elbit_location(row, desc), url, desc)
    except Exception as exc:
        return dict(id=key, url=url, title=title, failed=describe_error(exc))


def wix_postings():
    """Read the same complete job list used by the Wix positions page."""
    import base64, gzip, json

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        with page.expect_response(
            lambda r: urlsplit(r.url).hostname == "careers.wix.com"
            and urlsplit(r.url).path.endswith("/getAllPostings.ajax")
            and r.request.method != "OPTIONS",
            timeout=45000,
        ) as response:
            page.goto(PAGES["Wix"], wait_until="domcontentloaded", timeout=45000)
        result = response.value
        if not result.ok:
            raise SourceError(f"Wix listings returned HTTP {result.status}")
        postings = result.json()["result"]
        if isinstance(postings, str):
            postings = json.loads(gzip.decompress(base64.b64decode(postings)))
        browser.close()
    if not isinstance(postings, list) or not postings:
        raise SourceError("Missing Wix postings")
    return postings


def wix_locations():
    """Wix stores numeric office IDs. Join its public recruiting feed for city names."""
    import json
    from collectors import read, paginated

    def batch(offset):
        data = json.loads(
            read(
                f"https://api.smartrecruiters.com/v1/companies/Wix2/postings?country=il&limit=100&offset={offset}"
            )
        )
        rows = []
        for info in data["content"]:
            if (
                info["company"]["identifier"] != "Wix2"
                or info["location"]["country"].lower() != "il"
            ):
                raise SourceError(
                    "Wix location feed returned an unexpected employer or country"
                )
            rows.append((str(info["id"]), info))
        return data["totalFound"], rows

    return dict(paginated(batch))


def wix():
    from collectors import clean, listing

    rows = wix_postings()
    places = wix_locations()
    seen = set()
    for row in rows:
        if not row.get("country"):
            raise SourceError("Wix posting without a country")
        if row["country"].strip().lower() not in ("israel", "il", "ישראל"):
            continue
        key = str(row["postingNumber"])
        slug = row["_id"]
        if (
            not key.isdecimal()
            or not re.fullmatch(r"[a-zA-Z0-9_-]+", slug)
            or not slug.endswith(key)
        ):
            raise SourceError("Invalid Wix posting link")
        if key in seen:
            raise SourceError("Duplicate Wix posting number")
        seen.add(key)
        url = "https://careers.wix.com/position/" + slug
        try:
            info = places.get(key, {})
            location = info.get("location", {})
            city = location.get("city") or "Israel"
            if location.get("hybrid"):
                city += " (Hybrid)"
            elif row.get("isRemote") or location.get("remote"):
                city += " (Remote)"
            scope = (
                "Full-time"
                if row["isFulltime"]
                else info.get("typeOfEmployment", {}).get("label", "")
            )
            body = clean(row["jobDescription"])
            qualifications = clean(row["qualifications"])
            if not body or not qualifications:
                raise SourceError("Missing Wix description or qualifications")
            description = " ".join(
                [
                    scope,
                    "Student" if row.get("isStudent") else "",
                    "Intern" if row.get("isIntern") else "",
                    body,
                    qualifications,
                    clean(row.get("additionalInformation")),
                ]
            )
            yield listing(key, row["title"], city, url, description)
        except Exception as exc:
            yield dict(
                id=key,
                title=row.get("title", "Wix"),
                url=url,
                failed=describe_error(exc),
            )
    print(
        "Wix worldwide",
        len(rows),
        "Israel",
        len(seen),
        "matched location records",
        len(seen & places.keys()),
        flush=True,
    )
