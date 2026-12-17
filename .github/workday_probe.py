"""Read-only test of public Israel filters and job descriptions, without Telegram."""

import json
import time

from urllib.request import Request, urlopen
from employers import WD, wd

WD["Flex"] = "flextronics.wd1/Careers"


def check(name):
    page, api = wd(name)
    results = [name]

    def fetch(path, data=None):
        time.sleep(6)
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

        def walk(items, key):
            for f in items:
                if not isinstance(f, dict):
                    continue
                field = f.get("facetParameter") or key
                if f.get("descriptor") == "Israel":
                    yield key, f["id"], f.get("count")
                yield from walk(f.get("values", []), field)

        options = list(walk(data["facets"], None))
        results.append(
            ("facets", options, [f.get("facetParameter") for f in data["facets"]])
        )
        if options:
            key, code, count = options[0]
            query["appliedFacets"] = {key: [code]}
            data = fetch("/jobs", query)
        elif name != "KLA":
            query["searchText"] = "Israel"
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
                    row.get("timeType"),
                    row.get("additionalLocations"),
                    row.get("externalUrl"),
                )
            )
    except Exception as exc:
        results.append((type(exc).__name__, str(exc)[:90]))
    print("BOARD", results, flush=True)


for name in sorted(WD, key=lambda n: n not in ("Jabil", "Marvell", "Flex", "KLA")):
    check(name)
