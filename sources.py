from employers import PAGES
from browser_jobs import rendered, elbit, wix
from collectors import CANDIDATES, SourceError, describe_error
import re, time, subprocess, json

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
        raise SourceError("Missing job details")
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
        raise SourceError("Incomplete index")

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

    def safe_detail(row):
        try:
            return detail(row)
        except Exception as exc:
            key = row["data-job_id"]
            return dict(
                id=key,
                title=(
                    row.select_one("a").get_text(" ", strip=True)
                    if row.select_one("a")
                    else "Job " + key
                ),
                url=base + "job-description/?job_id=" + key,
                failed=describe_error(exc),
            )

    with ThreadPoolExecutor(2) as pool:
        yield from pool.map(
            safe_detail,
            [
                r
                for r in rows
                if re.search(
                    r"ISR\b|Israel|Migdal|Netanya", r.get_text(" ", strip=True), re.I
                )
            ],
        )


ACTIVE = [
    "Mobileye",
    "Israel Electric Corporation",
    "Amazon",
    "ADAMA",
    "Amdocs",
    "Google",
    "Apple",
]
SOURCES = {
    "Tower": tower,
    "Elbit Systems": elbit,
    "monday.com": lambda: rendered("monday.com"),
    "Wix": wix,
    "IBM": lambda: rendered("IBM"),
    **{name: CANDIDATES[name] for name in ACTIVE},
}
# Explicit lists prevent a new or disabled collector from creating weekly work.
WEEKLY = ("Rafael", "Intel", "KLA", "Medtronic", "Philips", "ZIM")
MONTHLY = (
    "Applied Materials",
    "Broadcom",
    "Flex",
    "GE HealthCare",
    "IAI",
    "Marvell",
    "Microsoft",
    "NVIDIA",
    "Plasan",
    "Plus500",
    "Qualcomm",
)
PAUSED = ("Check Point", "Jabil", "SAP")
MANUAL = WEEKLY + MONTHLY
