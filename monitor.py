import time
import hashlib, json, os, sys, html
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from match import rate, needs_review_alert
from sources import SOURCES, PAGES, WEEKLY, MONTHLY
from concurrent.futures import ThreadPoolExecutor
from collectors import IECBlocked, SourceError, describe_error
from alerts import notify, rating, card, deliver, alert_once

RETRY_DELAYS = (10, 30)
IEC = "Israel Electric Corporation"


def validate_count(name, count, records):
    # ADAMA checks the explicit zero-results message, filter and pagination
    # against the employer's own total before returning a complete result.
    if name == "ADAMA":
        return
    if not count and name != "SAP":
        raise SourceError("No job listings returned")
    previous = sum(row["miss"] == 0 for row in records.values())
    if count < previous * 0.5:
        raise SourceError(f"Listing count dropped from {previous} to {count}")


def collect(sources, state=None):
    """Retry each employer independently, before updating state or sending alerts."""

    def snapshot(name, reader):
        best = None
        best_count = -1
        for attempt, delay in enumerate((0, *RETRY_DELAYS), 1):
            if delay:
                time.sleep(delay)
            rows = {}
            error = None
            try:
                for row in reader():
                    rows[row["id"]] = row
                validate_count(name, len(rows), (state or {}).get(name, {}))
            except Exception as exc:
                error = exc
            failed = [row for row in rows.values() if row.get("failed")]
            if not failed and error is None:
                if attempt > 1:
                    print(f"{name} recovered on attempt {attempt}", flush=True)
                return rows.values(), None, attempt
            reason = (
                describe_error(error)
                if error
                else f"{len(failed)} unreadable listings ({failed[0]['failed']})"
            )
            print(f"{name} attempt {attempt}/3 failed: {reason}", flush=True)
            # If all attempts fail, keep the most complete single snapshot.
            count = len(rows) - len(failed)
            if count >= best_count:
                best_count = count
                best = rows.values(), error, attempt
        return best

    def replay(result):
        rows, error, attempt = result

        def read():
            yield from rows
            if error is not None:
                raise error

        read.attempt_note = (
            (
                "after 3 attempts · "
                if attempt == 3
                else f"after 3 attempts (using attempt {attempt}) · "
            )
            if error is not None or any(row.get("failed") for row in rows)
            else ""
        )
        return read

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            name: pool.submit(snapshot, name, reader)
            for name, reader in sources.items()
        }
        return {name: replay(task.result()) for name, task in futures.items()}


def iec_snapshot(reader, state, today):
    """Use a complete same-day snapshot only for an explicit IEC refusal."""
    try:
        return list(reader()), False
    except IECBlocked:
        cache = state.get("_iec_snapshot", {})
        if cache.get("date") != today or not cache.get("rows"):
            raise
        print("IEC: HTTP 403, using verified listings from earlier today", flush=True)
        return cache["rows"], True


def scan(sources, state, send=None):
    today = datetime.now(ZoneInfo("Asia/Jerusalem")).date().isoformat()
    summary = [
        "# Job monitor · " + today,
        f"Daily sources · {len(sources)} · Weekly links · {len(WEEKLY)} · Monthly links · {len(MONTHLY)}",
        "[Employer directory](https://github.com/Anyaleef/job-hunting-monitor/blob/main/EMPLOYERS.md)",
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
        note = getattr(reader, "attempt_note", "")
        records = state.setdefault(name, {})
        seen = set()
        count = 0
        unverified = 0
        failed = []
        try:
            if name == IEC:
                listings, cached = iec_snapshot(reader, state, today)
            else:
                listings, cached = reader(), False
            for j in listings:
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
                        failed.append(dict(j, failed=describe_error(exc)))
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
                # Keep edits to low-priority listings in the report. A new
                # listing, a reopening or a promotion still gets an alert.
                if (
                    section in ("Report only", "Unverified links")
                    and old.get("section") == section
                    and old.get("sent")
                    and old.get("miss", 0) < 2
                ):
                    item["sent"] = True
                    item["shown_date"] = old.get("shown_date")
                item["section"] = section
                groups[section].append(
                    f"- {label} · {name} · [{html.escape(title)}]({j['url']}) · {html.escape(loc)}  \n  {html.escape(why)}"
                )
                rank, emoji, kind = rating(grade, why)
                if rank != 5:
                    count += 1
                if send and item.get("shown_date") != today:
                    if section in ("Report only", "Unverified links"):
                        if not item.get("sent"):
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
                    if item.get("sent"):
                        text += "\n\n🤖 <b>Previously Notified</b>"
                    pending.append((rank, item, text))
            if failed:
                continue
            validate_count(name, len(seen), records)
            if cached:
                summary.append(
                    f"- {name} · HTTP 403 on recheck · {len(seen)} listings from earlier today · {count} matches"
                )
                continue
            if name == IEC:
                state["_iec_snapshot"] = {"date": today, "rows": listings}
                state.pop("_iec_blocked", None)
            for key, row in records.items():
                if key not in seen and row.get("miss_date") != today:
                    row["miss"] += 1
                    row["miss_date"] = today
            summary.append(
                f"- {name} · {unverified} links only · eligibility unknown"
                if unverified
                else f"- {name} · {len(seen)} checked · {count} matches"
            )
        except IECBlocked:
            # The public site denied access. Keep all previous job records
            # untouched and include IEC in the next Sunday manual check.
            state["_iec_blocked"] = today
            summary.append(
                f"- ⚠ [{IEC}]({PAGES[IEC]}) · Not scanned (HTTP 403). Manual check needed."
            )
            print(
                "::warning::IEC blocked this scan (HTTP 403). No fresh results available.",
                flush=True,
            )
        except Exception as exc:
            errors.append(
                f"{name} · {note}{len(seen)-len(failed)} processed · remaining count unknown ({describe_error(exc)}) {PAGES.get(name, '')}"
            )
        finally:
            if failed:
                errors.append(
                    f"{name} · {note}{len(seen)-len(failed)} processed · {len(failed)} unchecked · {PAGES.get(name,'')}"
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
    day = date.fromisoformat(today)
    if day.weekday() != 6 or state.get("_reminder_date") == today:
        return

    def links(names):
        return "\n".join(
            f'• <a href="{html.escape(PAGES[n])}">{html.escape(n)}</a>' for n in names
        )

    sections = [
        "<b>👀 Weekly job check reminder</b>",
        "These sites need a manual check. Openings are unconfirmed.",
        links(WEEKLY),
    ]
    if state.get("_iec_blocked"):
        sections.append("<b>Automatic access blocked</b>\n" + links([IEC]))
    if day.day <= 7:
        sections.append("<b>📅 Monthly check</b>\n" + links(MONTHLY))
    send("\n\n".join(sections))
    state["_reminder_date"] = today


def main():
    db = Path("state.json")
    state = json.loads(db.read_text(encoding="utf8")) if db.exists() else {}
    preview = os.getenv("GITHUB_EVENT_NAME") == "push"
    configured = not preview and all(
        os.getenv(s) for s in ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"]
    )
    report, errors = scan(
        collect(SOURCES, state), state, notify if configured else None
    )
    today = datetime.now(ZoneInfo("Asia/Jerusalem")).date().isoformat()
    if configured:
        try:
            reminder(state, today, notify)
        except Exception:
            errors.append("Telegram weekly reminder failed")
            report += "\nTelegram weekly reminder failed.\n"
    else:
        report += "\nTelegram disabled. See README.\n"
    print(report)
    Path(os.getenv("GITHUB_STEP_SUMMARY", "report.md")).write_text(
        report, encoding="utf8"
    )
    if preview:
        print("Preview only. Telegram and job history unchanged.")
        return int(bool(errors))

    handled = False
    if os.getenv("GITHUB_ACTIONS"):
        if errors:
            Path(os.environ["RUNNER_TEMP"], "job-errors.txt").write_text(
                "\n".join(errors), encoding="utf8"
            )
        if configured:
            try:
                alert_once(errors, state, today, notify)
                handled = True
            except Exception:
                print("Could not send scan warning. The workflow will retry.")
    Path("state.tmp").write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf8"
    )
    Path("state.tmp").replace(db)
    if errors and handled and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
            print("alert_handled=true", file=out)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
