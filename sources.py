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


def listings(page, selector, name):
    try:
        page.wait_for_selector(selector, state="attached", timeout=22000)
    except Exception:
        print(
            name,
            "listing page unavailable",
            page.title()[:90],
        )
        raise


def flex():
    from playwright.sync_api import sync_playwright

    root = "https://flextronics.wd1.myworkdayjobs.com"
    base = root + "/en-US/Careers?Location_Country=084562884af243748dad7c84c304d89a"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(base, wait_until="commit")
        links = {}
        for _ in range(40):
            listings(page, 'a[href*="/job/"]', "Flex")
            page.wait_for_timeout(1000)
            old = len(links)
            for a in soup(page.content()).select('a[href*="/job/"]'):
                path = urlsplit(urljoin(base, a["href"]))
                if path.netloc == urlsplit(root).netloc:
                    links[path.path] = a.get_text(" ", strip=True)
            if old == len(links):
                raise ValueError("Pagination stalled")
            nxt = page.locator(
                '[data-automation-id="paginationNext"],button[aria-label="next"],button[aria-label="Next"]'
            ).first
            if not nxt.is_visible() or not nxt.is_enabled():
                break
            nxt.click()
            page.wait_for_timeout(2000)
        else:
            raise ValueError("Incomplete list")
        print("Flex index size", len(links))
        failures = 0
        for path, title in links.items():
            url = root + path
            try:
                time.sleep(1)
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_selector(
                    'script[type="application/ld+json"],[data-automation-id="jobPostingDescription"],[data-automation-id="jobPostingPage"]',
                    state="attached",
                    timeout=12000,
                )
                d = soup(page.content())
                info = {}
                for tag in d.select('script[type="application/ld+json"]'):
                    try:
                        data = json.loads(tag.get_text())
                    except ValueError:
                        continue
                    if isinstance(data, dict) and data.get("@type") == "JobPosting":
                        info = data
                if info.get("description"):
                    desc = soup(info["description"]).get_text(" ", strip=True)
                    hours = str(info.get("employmentType", "")).replace("_", " ")
                    location = json.dumps(
                        info.get("jobLocation", {}), ensure_ascii=False
                    )
                    location = ", ".join(
                        re.findall(r'"addressLocality": "([^"]+)"', location)
                    ) or path.split("/")[-2].replace("-", " ")
                else:
                    page.wait_for_timeout(1400)
                    desc = page.locator("body").inner_text(timeout=4000)
                    if not re.search(
                        r"job summary|job description|תיאור המשרה|what a typical|job category",
                        desc,
                        re.I,
                    ):
                        raise ValueError("Job content unavailable")
                    location = path.split("/")[-2].replace("-", " ")
                    hours = ""
                yield job(path.split("_")[-1], title, location, url, hours + " " + desc)
            except Exception as exc:
                print("Flex detail unavailable", type(exc).__name__, page.title()[:80])
                failures += 1
                if failures >= 2:
                    break
        browser.close()
        if failures:
            raise ValueError("Incomplete job details")


def rafael():
    from playwright.sync_api import sync_playwright

    base = "https://career.rafael.co.il/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=__import__("os").getenv("CHROMIUM_PATH")
        )
        page = browser.new_page()
        page.goto(base, wait_until="commit")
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
            listings(page, 'a[href*="/job/"]', "Rafael")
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


SOURCES = {
    "Tower": tower,
    "Flex": flex,
}
