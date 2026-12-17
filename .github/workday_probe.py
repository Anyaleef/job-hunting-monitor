"""Check public Workday pages in a normal browser, without secrets or notifications."""

import os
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
    cards = samples = 0
    status = "No verified job cards"
    try:
        url = PAGES[name]
        if name in ("Jabil", "Marvell"):
            field = "Country" if name == "Marvell" else "Location_Country"
            url = wd(name)[0] + "?" + field + "=" + ISRAEL
        response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
        result.append(response.status)
        status = "Search page unavailable"
        if response.status >= 400:
            return
        links = page.locator('a[data-automation-id="jobTitle"]')
        links.first.wait_for()
        cards = links.count()
        result.append(("cards", cards))
        status = "Israel filter unconfirmed"
        places = page.locator('[data-automation-id="locations"]').all_inner_texts()
        result.append(("locations", places[:2]))
        if errors or not places or not all("israel" in x.lower() for x in places):
            return
        status = "Could not verify descriptions"
        for i in range(min(2, cards)):
            page.wait_for_timeout(4000)
            title = links.nth(i).inner_text().strip()
            links.nth(i).click()
            description = page.locator(
                '[data-automation-id="jobPostingDescription"]'
            ).first
            description.wait_for()
            page.get_by_role("heading", name=title, exact=True).first.wait_for()
            body = description.inner_text()
            result.append(("description", len(body)))
            if len(body) < 60:
                return
            samples += 1
            if errors:
                return
        status = "Sample available. Full coverage unverified."
    except BrowserTimeout:
        result.append("unavailable")
    except Exception as exc:
        result.append(type(exc).__name__)
    finally:
        page.close()
        if errors:
            status = "HTTP " + ", ".join(str(n) for n in sorted(set(errors)))
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(
                os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8"
            ) as summary:
                print(f"| {name} | {cards} | {samples} | {status} |", file=summary)
        print("BOARD", result, sorted(set(errors)), flush=True)


if os.getenv("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as summary:
        print(
            "## Workday availability check\n\nCounts cover the first page and up to two sample descriptions. Zero can indicate an inaccessible page.\n",
            file=summary,
        )
        print(
            "| Employer | Cards read | Descriptions read | Result |\n| --- | ---: | ---: | --- |",
            file=summary,
        )

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for name in [*WD, "Flex"]:
        check(browser, name)
    browser.close()
