"""Check public Workday pages in a normal browser, without secrets or notifications."""

from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
from employers import PAGES, WD, wd

ISRAEL = "084562884af243748dad7c84c304d89a"


def check(browser, name):
    page = browser.new_page()
    page.set_default_timeout(10000)
    errors = []

    def observe(response):
        if (
            response.status >= 400
            and urlsplit(response.url).hostname == urlsplit(PAGES[name]).hostname
        ):
            errors.append(response.status)

    page.on("response", observe)
    result = [name]
    try:
        url = PAGES[name]
        if name in ("Jabil", "Marvell"):
            field = "Country" if name == "Marvell" else "Location_Country"
            url = wd(name)[0] + "?" + field + "=" + ISRAEL
        response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
        result.append(response.status)
        if response.status >= 400:
            return
        links = page.locator('a[data-automation-id="jobTitle"]')
        links.first.wait_for()
        result.append(("cards", links.count()))
        places = page.locator('[data-automation-id="locations"]').all_inner_texts()
        result.append(("locations", places[:2]))
        if errors or not places or not all("israel" in x.lower() for x in places):
            return
        for i in range(min(2, links.count())):
            page.wait_for_timeout(4000)
            links.nth(i).click()
            description = page.locator(
                '[data-automation-id="jobPostingDescription"]'
            ).first
            description.wait_for()
            result.append(("description", len(description.inner_text())))
            if errors:
                return
    except BrowserTimeout:
        result.append("unavailable")
    except Exception as exc:
        result.append(type(exc).__name__)
    finally:
        page.close()
        print("BOARD", result, sorted(set(errors)), flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for name in [*WD, "Flex"]:
        check(browser, name)
    browser.close()
