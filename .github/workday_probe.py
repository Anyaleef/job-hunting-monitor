"""Confirm NVIDIA's Israel filter and sample listings including multi-location roles."""

from playwright.sync_api import sync_playwright
from employers import wd

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.set_default_timeout(12000)
    url = wd("NVIDIA")[0] + "?locationHierarchy1=2fcb99c455831013ea52bbe14cf9326c"
    errors = []

    def observe(r):
        if r.status >= 400:
            errors.append(r.status)
        if r.url.endswith("/jobs") and r.ok and r.request.method == "POST":
            data = r.json()
            print(
                "BOARD",
                data["total"],
                [
                    (
                        f.get("facetParameter"),
                        [
                            (x.get("facetParameter"), x.get("descriptor"))
                            for x in f["values"][:2]
                        ],
                    )
                    for f in data["facets"]
                ],
                flush=True,
            )

    page.on("response", observe)
    try:
        response = page.goto(url, wait_until="domcontentloaded")
        print("BOARD", response.status, flush=True)
        if response.ok:
            links = page.locator('a[data-automation-id="jobTitle"]')
            links.first.wait_for()
            print(
                "BOARD",
                page.locator("body").inner_text()[:500].replace("\n", " "),
                flush=True,
            )
            if not errors:
                page.wait_for_timeout(6000)
                links.first.click()
                page.locator(
                    '[data-automation-id="jobPostingDescription"]'
                ).first.wait_for()
                print(
                    "BOARD detail",
                    len(
                        page.locator(
                            '[data-automation-id="jobPostingDescription"]'
                        ).first.inner_text()
                    ),
                )
    except Exception as exc:
        print("BOARD", type(exc).__name__)
    finally:
        print("BOARD", errors)
        browser.close()
