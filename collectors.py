"""Public listings from employer career sites. Fail closed on broken pagination."""

import json, re, time, subprocess
from urllib.parse import urljoin, urlsplit
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from employers import PAGES, endpoint, EIGHT


class SourceError(ValueError):
    """A diagnostic written by the monitor, safe for logs and Telegram."""


def describe_error(exc):
    if isinstance(exc, SourceError):
        return str(exc)
    if isinstance(exc, subprocess.CalledProcessError):
        return {
            6: "Host lookup failed",
            7: "Connection failed",
            22: "HTTP request rejected",
            28: "Request timed out",
            35: "TLS connection failed",
        }.get(exc.returncode, f"Request failed (exit {exc.returncode})")
    if type(exc).__name__ == "TimeoutError":
        return "Timed out waiting for the careers page"
    if isinstance(exc, json.JSONDecodeError):
        return "Invalid JSON from careers site"
    if isinstance(exc, KeyError):
        return "Expected job field missing"
    if isinstance(exc, (AttributeError, IndexError)):
        return "Expected page element missing"
    # Arbitrary exception strings may contain URLs, credentials or HTML.
    frame = exc.__traceback__
    if frame:
        while frame.tb_next:
            frame = frame.tb_next
        return f"{type(exc).__name__} in {frame.tb_frame.f_code.co_name} at line {frame.tb_lineno}"
    return type(exc).__name__


def read(url):
    raw = subprocess.check_output(
        ["curl", "-fsSL", "--max-time", "25", "--proto", "=https", url]
    )
    return raw.decode("utf8")


def doc(s):
    return BeautifulSoup(s, "html.parser")


def plain(d):
    return " ".join(d.get_text(" ", strip=True).split())


def clean(s):
    return plain(doc(s or ""))


def listing(key, title, location, url, description):
    if (
        not key
        or not title
        or not location
        or len(description) < 60
        or urlsplit(url).scheme != "https"
    ):
        raise SourceError("Missing vacancy fields")
    return dict(
        id=str(key),
        title=title.strip(),
        location=location,
        url=url,
        description=" ".join(description.split()),
    )


def details(rows, fetch):
    """Isolate failures, bound traffic and stop on repeated access errors."""
    errors = 0
    for key, title, location, url in rows:
        try:
            if errors >= 3:
                raise SourceError("Skipped after repeated detail failures")
            time.sleep(0.7)
            body = fetch(key, url)
            result = listing(key, title, location, url, body)
            errors = 0
        except Exception as e:
            errors += 1
            result = dict(id=str(key), title=title, url=url, failed=describe_error(e))
        yield result


def paginated(fetch):
    rows = {}
    total = None
    for _ in range(60):
        count, page = fetch(len(rows))
        if total is None:
            total = int(count)
        elif int(count) != total:
            raise SourceError("Listing total changed during pagination")
        old = len(rows)
        rows.update((r[0], r) for r in page)
        if len(rows) == total:
            return list(rows.values())
        if len(rows) <= old or len(rows) > total:
            break
        time.sleep(0.5)
    raise SourceError("Incomplete results")


def parallel_details(rows, fetch):
    # Limit these two large, independent catalogs to two requests each.
    with ThreadPoolExecutor(2) as pool:
        streams = [pool.submit(list, details(rows[i::2], fetch)) for i in range(2)]
        for stream in streams:
            yield from stream.result()


def mobileye():
    base = PAGES["Mobileye"]
    d = doc(read(base))
    rows = d.select(".jobItem")
    count = re.search(r"(\d+) open positions", plain(d), re.I)
    if not rows or (count and int(count[1]) != len(rows)):
        raise SourceError("Incomplete index")
    for r in rows:
        loc = plain(r.select_one(".tagItem"))
        if loc not in {
            "Haifa",
            "Tel-Aviv",
            "Tel Aviv",
            "Jerusalem",
            "Ramat Gan",
            "Herzliya",
            "Petah Tikva",
            "Yokneam",
            "Israel",
        }:
            continue
        href = r.select_one('a[href^="/jobs/"]')["href"]
        yield listing(
            href.split("/")[-1],
            plain(r.select_one(".jobTitle")),
            loc,
            urljoin(base, href),
            plain(r),
        )


class IECBlocked(SourceError):
    """The public IEC site explicitly denied the browser request."""


def iec_cards(url):
    try:
        cards = doc(read(url)).select(".job_item")
        if cards:
            return cards
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 22:
            raise
    # The public index sometimes rejects plain HTTP clients on Actions.
    # Use the same Chromium setup as the other rendered employer pages.
    from playwright.sync_api import sync_playwright

    print("IEC: checking careers page in Chromium", flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
        if response is not None and response.status == 403:
            raise IECBlocked("IEC careers page returned HTTP 403 in Chromium")
        if response is not None and response.status >= 400:
            raise SourceError(
                f"IEC careers page returned HTTP {response.status} in Chromium"
            )
        page.locator(".job_item").first.wait_for(state="attached", timeout=12000)
        cards = doc(page.content()).select(".job_item")
        browser.close()
    if not cards:
        raise SourceError("No IEC job cards found in Chromium")
    return cards


def iec():
    for r in iec_cards(PAGES["Israel Electric Corporation"]):
        text = plain(r.select_one(".job_item_main_part_title"))
        m = re.search(r"\d{4,}", text)
        key = m[0]
        place = plain(r.select_one(".career_location")).removeprefix("מיקום").strip()
        yield listing(
            key,
            text[m.end() :].strip(),
            place,
            "https://careers.iec.co.il/order/" + key + "/",
            plain(r),
        )


def amazon():
    def fetch(offset):
        d = json.loads(
            read(endpoint("Amazon")[0].replace("offset=0", "offset=" + str(offset)))
        )
        return d["hits"], [(r["id"], r) for r in d["jobs"]]

    for key, r in paginated(fetch):
        if r["country_code"] != "ISR":
            raise SourceError("Wrong market")
        body = " ".join(
            clean(r.get(k))
            for k in [
                "job_schedule_type",
                "description",
                "basic_qualifications",
                "preferred_qualifications",
            ]
        )
        job = listing(
            key,
            r["title"],
            r["location"],
            "https://www.amazon.jobs" + r["job_path"],
            body,
        )
        # Keep optional qualifications out of the degree gate.
        job["degree_text"] = "\n".join(
            clean(r.get(k)) for k in ("description", "basic_qualifications")
        )
        yield job


def eightfold(name):
    root = "https://" + EIGHT[name]
    search = endpoint(name)[0]

    def fetch(offset):
        d = json.loads(read(search.replace("start=0", "start=" + str(offset))))["data"]
        return d["count"], [(r["id"], r) for r in d["positions"]]

    rows = []
    for key, r in paginated(fetch):
        loc = ", ".join(r["locations"])
        if not re.search(r"\bIsrael\b|\bIL\b", loc, re.I):
            continue
        rows.append((key, r["name"], loc, root + "/careers/job/" + str(key)))

    def detail(key, url):
        data = json.loads(
            read(
                root
                + "/api/pcsx/position_details?position_id="
                + str(key)
                + "&"
                + search.split("?")[1].split("&")[0]
            )
        )["data"]
        if str(data["id"]) != str(key):
            raise SourceError("Mismatched ID")
        return clean(data["jobDescription"])

    yield from details(rows, detail)


def google():
    base = PAGES["Google"]

    def fetch(offset):
        d = doc(read(base + "&page=" + str(offset // 20 + 1)))
        total = int(re.search(r"(\d+) jobs matched", plain(d))[1])
        rows = []
        for a in d.select('a[href^="jobs/results/"]'):
            r = a.find_parent("li")
            key = a["href"].split("/")[2].split("-")[0]
            place = " ".join(plain(x) for x in r.select(".r0wTof"))
            if "Israel" not in place:
                raise SourceError("Check country")
            rows.append(
                (
                    key,
                    plain(r.h3),
                    place,
                    "https://www.google.com/about/careers/applications/"
                    + a["href"].split("?")[0],
                )
            )
        return total, rows

    def detail(key, url):
        body = plain(doc(read(url)).main)
        if "qualifications" not in body.lower():
            raise SourceError("No qualifications")
        return body

    yield from parallel_details(paginated(fetch), detail)


def apple_data(url):
    page = doc(read(url))
    s = next(
        a.text for a in page.select("script") if "__staticRouterHydrationData" in a.text
    )
    return json.loads(json.JSONDecoder().raw_decode(s.split("JSON.parse(")[1])[0])[
        "loaderData"
    ]


def apple():
    summaries = {}

    def fetch(offset):
        data = apple_data(PAGES["Apple"] + "&page=" + str(offset // 20 + 1))["search"]
        rows = []
        for r in data["searchResults"]:
            place = ", ".join(
                x["name"] for x in r["locations"] if x["countryName"] == "Israel"
            )
            if not place:
                raise SourceError("Check country")
            summaries[r["id"]] = r
            rows.append(
                (
                    r["id"],
                    r["postingTitle"],
                    place,
                    "https://jobs.apple.com/en-il/details/"
                    + r["id"]
                    + "/"
                    + r["transformedPostingTitle"],
                )
            )
        return data["totalRecords"], rows

    def detail(key, url):
        r = summaries[key]
        hours = float(r.get("standardWeeklyHours") or 0)
        if hours >= 40:
            return (
                f"Apple lists {hours:g} weekly hours. "
                + (r.get("jobSummary") or "")
                + " "
                + r["postingTitle"]
                + " "
                + ("Standard weekly schedule.")
            )
        data = apple_data(url)["jobDetails"]["jobsData"]
        if data["jobNumber"] != key:
            raise SourceError("Job ID mismatch")
        return " ".join(
            str(data.get(k) or "")
            for k in (
                "jobSummary",
                "description",
                "minimumQualifications",
                "preferredQualifications",
                "employmentType",
            )
        )

    for row in parallel_details(paginated(fetch), detail):
        row["weekly_hours"] = float(
            summaries[row["id"]].get("standardWeeklyHours") or 0
        )
        yield row


def successfactors(name):
    base = PAGES[name]

    def fetch(offset):
        d = doc(read(base + ("&" if "?" in base else "?") + "startrow=" + str(offset)))
        text = plain(d)
        if "There are currently no open positions matching" in text:
            if (
                offset
                or d.select_one("tr.data-row")
                or (
                    name == "ADAMA"
                    and not (
                        d.select_one('input[name="locationsearch"][value="Israel"]')
                        and re.search(r"\b0 most recent jobs posted by ADAMA\b", text)
                    )
                )
            ):
                raise SourceError("Unverified empty search results")
            return 0, []
        total = re.search(r"Results [\d,]+ . [\d,]+ of ([\d,]+)", text)
        if not total or not d.select_one("tr.data-row"):
            raise SourceError("Missing search total or listing rows")
        count = int(total[1].replace(",", ""))
        if not count:
            raise SourceError("Inconsistent search total")
        rows = []
        for r in d.select("tr.data-row"):
            a = r.select_one("a.jobTitle-link")
            place = plain(r.select_one(".jobLocation"))
            rows.append(
                (
                    a["href"].strip("/").split("/")[-1],
                    plain(a),
                    place,
                    urljoin(base, a["href"]),
                )
            )
        return count, rows

    yield from details(
        paginated(fetch), lambda k, u: plain(doc(read(u)).select_one(".jobdescription"))
    )


CANDIDATES = {
    "Amazon": amazon,
    "Mobileye": mobileye,
    "Israel Electric Corporation": iec,
    "Google": google,
    "Apple": apple,
    **{n: lambda n=n: eightfold(n) for n in EIGHT},
    **{n: lambda n=n: successfactors(n) for n in ["SAP", "ADAMA"]},
}
