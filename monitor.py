import hashlib, json, os, sys, urllib.request, html
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from match import rate
from sources import SOURCES


def notify(message):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    payload = json.dumps(
        dict(
            chat_id=os.environ["TELEGRAM_CHAT_ID"],
            text=message,
            disable_web_page_preview=True,
        )
    ).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot" + token + "/sendMessage",
        payload,
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        if not json.load(r)["ok"]:
            raise ValueError("Delivery failed")


def scan(sources, state, send=None):
    today = datetime.now(ZoneInfo("Asia/Jerusalem")).date().isoformat()
    summary = [
        "# Job monitor · " + today,
        "- [Rafael](https://career.rafael.co.il/) · paused after site denied GitHub access. Check manually.",
    ]
    errors = []
    groups = {
        k: []
        for k in ["Strong", "Potential", "Borderline", "Review", "Unverified links"]
    }
    for name, reader in sources.items():
        records = state.setdefault(name, {})
        seen = set()
        count = 0
        unverified = 0
        try:
            for j in reader():
                key = j["id"]
                if key in seen:
                    continue
                seen.add(key)
                if j.get("index_only"):
                    unverified += 1
                    grade, why = (
                        "Unverified links",
                        "Description unavailable. Check workdays and degree requirements.",
                    )
                else:
                    grade, why = rate(j)
                fingerprint = hashlib.sha256(
                    json.dumps([j, grade, why], sort_keys=True).encode()
                ).hexdigest()
                old = records.get(key, {})
                changed = old.get("hash") != fingerprint or old.get("miss", 0) >= 2
                item = dict(
                    hash=fingerprint,
                    last=today,
                    first=old.get("first", today),
                    miss=0,
                    grade=grade,
                    title=j["title"],
                    url=j["url"],
                )
                records[key] = item
                if not changed and "sent" in old:
                    item["sent"] = old["sent"]
                if grade == "Excluded":
                    continue
                label = (
                    (
                        "New"
                        if not old
                        else "Reopened" if old.get("miss", 0) >= 2 else "Updated"
                    )
                    if changed
                    else "Open"
                )
                title = " ".join(j["title"].split())[:160]
                loc = " ".join(j["location"].split())[:90]
                groups[grade].append(
                    f"- {label} · {name} · [{html.escape(title)}]({j['url']}) · {html.escape(loc)}  \n  {html.escape(why)}"
                )
                if grade not in ("Review", "Unverified links"):
                    count += 1
                    if send and not item.get("sent"):
                        try:
                            send(
                                f"{grade} · {name} · {loc}\n{title}\n{why}\n{j['url']}"
                            )
                            item["sent"] = True
                        except Exception:
                            errors.append(
                                "Telegram delivery failed for " + name + " " + key
                            )
            if not seen:
                raise ValueError("Empty index")
            if len(seen) < sum(x["miss"] == 0 for x in records.values()) * 0.5:
                raise ValueError("Unexpected drop")
            for key, row in records.items():
                if key not in seen and row.get("miss_date") != today:
                    row["miss"] += 1
                    row["miss_date"] = today
            summary.append(
                f"- {name} · {unverified} links only · eligibility unknown"
                if unverified
                else f"- {name} · {len(seen)} checked · {count} matches"
            )
        except Exception as exc:
            errors.append(
                f"{name} incomplete after {len(seen)} listings ({type(exc).__name__})"
            )
    for grade, rows in groups.items():
        summary += ["\n## " + grade + " · " + str(len(rows)), *rows]
    if errors:
        summary[1:1] = ["- ⚠ " + e for e in errors]
    return "\n".join(summary) + "\n", errors


if __name__ == "__main__":
    db = Path("state.json")
    state = json.loads(db.read_text(encoding="utf8")) if db.exists() else {}
    configured = all(os.getenv(s) for s in ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"])
    report, errors = scan(SOURCES, state, notify if configured else None)
    if not configured:
        report += "\nTelegram disabled. See README.\n"
    print(report)
    Path(os.getenv("GITHUB_STEP_SUMMARY", "report.md")).write_text(
        report, encoding="utf8"
    )
    Path("state.tmp").write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf8"
    )
    Path("state.tmp").replace(db)
    sys.exit(int(bool(errors)))
