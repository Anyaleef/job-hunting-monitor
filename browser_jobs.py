"""Render official public job pages when listings require JavaScript."""

import re
from urllib.parse import urlsplit, parse_qs
from playwright.sync_api import sync_playwright
from employers import PAGES
from collectors import details, SourceError, describe_error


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
            "Wix": 'a[href*="/position/"]',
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
                    "careers.wix.com",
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
                elif name == "Wix":
                    k = path.path.split("/")[-1]
                    title, loc = lines[0] if lines else "", "Tel Aviv"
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
            elif name == "Wix":
                btn = page.get_by_text("Load More Positions", exact=True).first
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
            pattern = (
                r"Showing (\d+) positions"
                if name == "Wix"
                else r"Tel-Aviv, IL\s*(\d+) positions"
            )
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

        if name == "Wix":
            for k, title, loc, url in rows.values():
                desc = body(k, url)
                title = page.locator("h1").first.inner_text()
                if not title or len(desc) < 150:
                    raise SourceError("Missing posting")
                yield dict(id=k, title=title, location=loc, url=url, description=desc)
        else:
            yield from details(rows.values(), body)
        browser.close()


def elbit():
    """Read the public job cards delivered by the Elbit careers page."""

    jobs = []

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
                jobs.extend(rows)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.on("response", receive)
        page.goto(PAGES["Elbit Systems"], wait_until="commit")
        page.get_by_text(re.compile("זיהוי דרישה")).first.wait_for(timeout=25000)
        page.wait_for_timeout(1100)
        total = int(
            re.search(r"מתוך\s+([\d,]+)\s+משרות", page.locator("body").inner_text())[
                1
            ].replace(",", "")
        )
        browser.close()
    unique = {str(j["jobId"]): j for j in jobs}
    if len(unique) != total:
        raise SourceError("Elbit listing count mismatch")
    for key, row in unique.items():
        yield elbit_job(key, row)


def elbit_job(key, row):
    from collectors import clean, listing
    from html import unescape

    if not key.isdecimal():
        raise SourceError("Invalid job ID")
    url = "https://elbitsystemscareer.com/job/?jid=" + key
    title = unescape(str(row.get("jobTitle") or ""))
    try:
        place = row.get("locationAddress") or row.get("area") or "Israel"
        desc = " ".join(
            clean(unescape(str(row.get(k) or "")))
            for k in ("employmentType", "description", "requirements", "skills")
        )
        return listing(key, title, str(place), url, desc)
    except Exception as exc:
        return dict(id=key, url=url, title=title, failed=describe_error(exc))
