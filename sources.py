import re, time, subprocess, json
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor


def get(url, body=None):
    args = ["curl", "-fsSL", "--retry", "2", "--max-time", "35", "--proto", "=https"]
    if body is not None:
        args += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    return subprocess.check_output(args + [url]).decode("utf8")


def soup(html):
    return BeautifulSoup(html, "html.parser")


def job(key, title, location, url, description):
    if not title or len(description) < 60:
        raise ValueError("Missing job details")
    return dict(
        id=str(key),
        title=title.strip(),
        location=location,
        url=url,
        description=" ".join(description.split()),
    )


def tower():
    base = "https://careers.towersemi.com/"
    doc = soup(get(base + "search-jobs/"))
    rows = doc.select(".jobs-table tr[data-job_id]")
    count = int(re.search(r"\d+", doc.select_one(".jobs-results-count").text)[0])
    if len(rows) != count:
        raise ValueError("Incomplete index")

    def detail(row):
        time.sleep(0.8)
        key = row["data-job_id"]
        url = base + "job-description/?job_id=" + key
        d = soup(get(url))
        return job(
            key,
            d.select_one(".cs-job-title").text,
            row.select_one(".location-cell").text,
            url,
            d.select_one(".sf-job-description").get_text(" ", strip=True),
        )

    with ThreadPoolExecutor(2) as pool:
        yield from pool.map(
            detail,
            [
                r
                for r in rows
                if re.search(r"ISR\b|Israel|Migdal|Netanya", r.text, re.I)
            ],
        )


def flex():
    root = "https://flextronics.wd1.myworkdayjobs.com"
    base = root + "/wday/cxs/flextronics/Careers"
    offset = 0
    while True:
        raw = get(
            base + "/jobs",
            {
                "appliedFacets": {
                    "Location_Country": ["084562884af243748dad7c84c304d89a"]
                },
                "limit": 20,
                "offset": offset,
                "searchText": "",
            },
        )
        if raw.lstrip().startswith("<"):
            raise ValueError("Workday did not return listings")
        response = json.loads(raw)
        if not offset:
            total = int(response["total"])
        rows = response["jobPostings"]
        if not rows:
            raise ValueError("Incomplete index")
        for row in rows:
            path = row["externalPath"]
            if not path.startswith("/job/"):
                raise ValueError("Unexpected path")
            time.sleep(0.6)
            info = json.loads(get(base + path))["jobPostingInfo"]
            yield job(
                info.get("jobReqId") or path,
                info["title"],
                info.get("location") or row["locationsText"],
                root + "/en-US/Careers" + path,
                info.get("timeType", "")
                + " "
                + soup(info["jobDescription"]).get_text(" ", strip=True),
            )
        offset += len(rows)
        if offset >= total:
            break


def rafael():
    from playwright.sync_api import sync_playwright

    base = "https://career.rafael.co.il/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=__import__("os").getenv("CHROMIUM_PATH")
        )
        page = browser.new_page()
        page.goto(base, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        index = page.get_by_role(
            "link", name=re.compile("כל המשרות|חיפוש משרות|למשרות הפתוחות")
        )
        if index.count():
            href = index.first.get_attribute("href")
            if href and urlsplit(urljoin(base, href)).netloc == urlsplit(base).netloc:
                page.goto(urljoin(base, href), wait_until="domcontentloaded")
        links = {}
        for _ in range(50):
            page.wait_for_selector('a[href*="/job/"]', state="attached", timeout=15000)
            page.evaluate("window.scrollTo(0,document.body.scrollHeight)")
            page.wait_for_timeout(1800)
            old = len(links)
            for a in soup(page.content()).select('a[href*="/job/"]'):
                path = urlsplit(urljoin(base, a["href"]))
                m = re.match(r"/job/(\d+)/?$", path.path)
                if m and path.netloc == urlsplit(base).netloc:
                    links[m[1]] = base + "job/" + m[1] + "/"
            more = page.get_by_text(
                re.compile(
                    r"^(?:טען עוד|הצג עוד|משרות נוספות|לעוד משרות|הבא|טען משרות נוספות)$"
                )
            ).first
            if more.is_visible():
                if len(links) == old:
                    raise ValueError("Pagination stalled")
                more.click()
            elif len(links) == old:
                break
        else:
            raise ValueError("Incomplete index")
        for key, url in links.items():
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(900)
            d = soup(page.content())
            main = d.select_one("main") or d.body
            for x in main.select("nav,footer,header,form,aside,script,style"):
                x.decompose()
            title = d.select_one("h1").get_text(strip=True)
            text = re.split(
                r"משרות נוספות|משרות דומות", main.get_text(" ", strip=True)
            )[0]
            if not re.search(
                "דרישות|מה אנחנו מחפשים|מה נדרש|התפקיד|אנחנו מחפשים", text
            ):
                raise ValueError("Unrecognized job page")
            place = re.search("צפון|חיפה|מרכז|דרום|באר שבע|כרמיאל|קריות", text[:350])
            yield job(key, title, place[0] if place else "Israel", url, text)
        browser.close()


SOURCES = {"Tower": tower, "Flex": flex, "Rafael": rafael}
