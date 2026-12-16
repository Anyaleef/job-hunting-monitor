import hashlib, json, os, sys, html
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from match import rate, needs_review_alert
from sources import SOURCES, PAGES, MANUAL
from concurrent.futures import ThreadPoolExecutor


from alerts import notify, rating, card, deliver


def collect(sources):
    """Parallel requests across employers, sequential requests within each new source."""

    def snapshot(reader):
        rows = []
        try:
            for row in reader():
                rows.append(row)
        except Exception as exc:
            return rows, exc
        return rows, None

    def replay(future):
        rows, error = future.result()
        yield from rows
        if error is not None:
            raise error

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            name: pool.submit(snapshot, reader) for name, reader in sources.items()
        }
        return {name: lambda task=f: replay(task) for name, f in futures.items()}


def scan(sources, state, send=None):
    today = datetime.now(ZoneInfo("Asia/Jerusalem")).date().isoformat()
    summary = [
        "# Job monitor · " + today,
        f"Daily sources · {len(sources)} · Sunday links · {len(MANUAL)}",
        " · ".join(f"[{name}]({PAGES[name]})" for name in MANUAL),
        "",
    ]
    errors = []
    pending = []
    groups = {
        k: []
        for k in [
            "Strong",
            "Potential",
            "Borderline",
            "Review",
            "Report only",
            "Unverified links",
        ]
    }
    for name, reader in sources.items():
        records = state.setdefault(name, {})
        seen = set()
        count = 0
        unverified = 0
        failed = []
        try:
            for j in reader():
                key = j["id"]
                if key in seen:
                    continue
                seen.add(key)
                if j.get("failed"):
                    failed.append(j)
                    continue
                if j.get("index_only"):
                    unverified += 1
                    grade, why = (
                        "Unverified links",
                        "Description unavailable. Check workdays and degree requirements.",
                    )
                else:
                    try:
                        grade, why = rate(j)
                    except Exception as exc:
                        failed.append(dict(j, failed=type(exc).__name__))
                        continue
                fingerprint = hashlib.sha256(
                    json.dumps(
                        [
                            {k: v for k, v in j.items() if k != "degree_text"},
                            grade,
                            why,
                        ],
                        sort_keys=True,
                    ).encode()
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
                    item["shown_date"] = old.get("shown_date")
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
                section = grade
                if grade == "Review" and not needs_review_alert(
                    j["title"] + " " + j.get("description", ""), why
                ):
                    section = "Report only"
                item["section"] = section
                groups[section].append(
                    f"- {label} · {name} · [{html.escape(title)}]({j['url']}) · {html.escape(loc)}  \n  {html.escape(why)}"
                )
                rank, emoji, kind = rating(grade, why)
                if rank != 5:
                    count += 1
                if send and item.get("shown_date") != today:
                    if item.get("sent") or section in (
                        "Report only",
                        "Unverified links",
                    ):
                        pending.append((rank, item, None))
                        continue
                    text = card(
                        emoji,
                        kind,
                        name,
                        title,
                        loc,
                        why,
                        j["url"],
                    )
                    pending.append((rank, item, text))
            if failed:
                continue
            if not seen and name != "SAP":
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
                f"{name} · {len(seen)-len(failed)} processed · remaining count unknown ({type(exc).__name__}) {PAGES.get(name, '')}"
            )
        finally:
            if failed:
                errors.append(
                    f"{name} · {len(seen)-len(failed)} processed · {len(failed)} unchecked · {PAGES.get(name,'')}"
                )
                errors.extend(
                    f"{name} #{j['id']} ({j['failed']}) {j['url']}" for j in failed
                )
    if pending:
        deliver(pending, send, today, errors)
    for grade, rows in groups.items():
        summary += ["\n## " + grade + " · " + str(len(rows)), *rows]
    if errors:
        summary[1:1] = ["- ⚠ " + e for e in errors]
    return "\n".join(summary) + "\n", errors


def reminder(state, today, send):
    if date.fromisoformat(today).weekday() != 6 or state.get("_reminder_date") == today:
        return
    flex = html.escape(PAGES["Flex"])
    rafael = PAGES["Rafael"]
    extra = "".join(
        f'\n• <a href="{html.escape(PAGES[n])}">{html.escape(n)}</a>'
        for n in MANUAL
        if n not in ("Flex", "Rafael")
    )
    send(
        "<b>👀 Weekly job check reminder</b>\n\n"
        f'• Flex · Israel openings\n<a href="{flex}">{flex}</a>\n\n'
        f'• Rafael · Careers\n<a href="{rafael}">{rafael}</a>\n' + extra
    )
    state["_reminder_date"] = today


if __name__ == "__main__":
    # Clearing the Telegram chat does not clear the job history stored here.
    db = Path("state.json")
    state = json.loads(db.read_text(encoding="utf8")) if db.exists() else {}
    configured = all(os.getenv(s) for s in ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"])
    reminder_failed = False
    if configured:
        try:
            reminder(
                state,
                datetime.now(ZoneInfo("Asia/Jerusalem")).date().isoformat(),
                notify,
            )
        except Exception:
            reminder_failed = True
    report, errors = scan(collect(SOURCES), state, notify if configured else None)
    if reminder_failed:
        errors.append("Telegram weekly reminder failed")
        report += "\nTelegram weekly reminder failed.\n"
    if not configured:
        report += "\nTelegram disabled. See README.\n"
    if os.getenv("GITHUB_ACTIONS") and errors:
        Path(os.environ["RUNNER_TEMP"], "job-errors.txt").write_text(
            "\n".join(errors), encoding="utf8"
        )
    print(report)
    Path(os.getenv("GITHUB_STEP_SUMMARY", "report.md")).write_text(
        report, encoding="utf8"
    )
    Path("state.tmp").write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf8"
    )
    Path("state.tmp").replace(db)
    sys.exit(int(bool(errors)))
