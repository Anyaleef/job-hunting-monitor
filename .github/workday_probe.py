"""Read-only test of public Israel filters and job descriptions, without Telegram."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from employers import WD, wd

WD["Flex"] = "flextronics.wd1/Careers"


def check(name):
    page, api = wd(name)
    results = [name]

    def fetch(path, data=None):
        time.sleep(1)
        req = Request(
            api + path,
            data=json.dumps(data).encode() if data else None,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Referer": page,
            },
        )
        with urlopen(req, timeout=25) as r:
            if "json" not in r.headers.get("Content-Type", ""):
                raise ValueError("non-JSON response")
            return json.load(r)

    try:
        query = dict(appliedFacets={}, limit=20, offset=0, searchText="")
        data = fetch("/jobs", query)
        results.append(("total", data["total"]))

        def walk(items):
            for f in items:
                if isinstance(f, dict):
                    if f.get("descriptor") == "Israel":
                        results.append(("filter", f.get("id"), f.get("count")))
                    yield from walk(f.get("values", []))

        for facet in data["facets"]:
            results.append(facet.get("facetParameter"))
            list(walk(facet["values"]))
        if name != "KLA":
            query["appliedFacets"] = {
                "locationCountry": ["084562884af243748dad7c84c304d89a"]
            }
            data = fetch("/jobs", query)
        results.append(
            (
                "filtered",
                data["total"],
                [j.get("locationsText") for j in data["jobPostings"][:3]],
            )
        )
        if data["jobPostings"]:
            row = fetch(data["jobPostings"][0]["externalPath"])["jobPostingInfo"]
            results.append(
                (
                    "detail",
                    row.get("location"),
                    len(row.get("jobDescription", "")),
                    row.get("country"),
                    list(row.keys()),
                )
            )
    except Exception as exc:
        results.append((type(exc).__name__, str(exc)[:90]))
    print("BOARD", results, flush=True)


with ThreadPoolExecutor(4) as pool:
    list(pool.map(check, WD))
