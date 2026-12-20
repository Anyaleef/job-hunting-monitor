import json, os, urllib.request, time
from pathlib import Path
from html import escape

_last_send = 0.0


def notify(message):
    global _last_send
    time.sleep(max(0, 1.1 - (time.monotonic() - _last_send)))
    _last_send = time.monotonic()
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    payload = json.dumps(
        dict(
            chat_id=os.environ["TELEGRAM_CHAT_ID"],
            text=message,
            parse_mode="HTML",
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


def rating(grade, why):
    if grade == "Strong":
        return 1, "🥰", "Strong"
    if grade == "Potential":
        if "% workload" in why:
            return 3, "🧐", "Potential · Percentage-based"
        return 2, "😊", "Potential"
    if grade == "Borderline":
        return 4, "🫪", "Borderline"
    return 5, "😶‍🌫️", "Manual review"


def card(emoji, kind, name, title, loc, why, url):
    heading = f"{emoji} <b>{kind} · {escape(name)} · {escape(loc)}</b>"
    position = f'<a href="{escape(url)}">{escape(title)}</a>'
    notes = "".join("\n• " + escape(note) for note in why.split(" · ") if note)
    return heading + "\n" + position + notes


def numbered(text, number):
    return text.replace("<b>", f"<b>{number}. ", 1)


def send_digest(pending, send, today):
    header = (
        "😶‍🌫️ <b>Manual review</b>"
        if len(pending) == 1
        else f"😶‍🌫️ <b>Manual review · {len(pending)} new or updated positions</b>"
    )
    batch = []

    def flush():
        send(header + "\n\n" + "\n\n".join(text for _, text in batch))
        for item, _ in batch:
            item["sent"] = True
            item["shown_date"] = today

    for index, (item, text) in enumerate(pending, 1):
        if len(pending) > 1:
            text = numbered(text, index)
        if (
            batch
            and sum(len(x.encode("utf-16-le")) + 4 for _, x in batch)
            + len(text.encode("utf-16-le"))
            > 7600
        ):
            flush()
            batch = []
        batch.append((item, text))
    if batch:
        flush()


def report_summary(previous, quiet):
    sections = []
    if previous:
        matches = sum(rank != 5 for rank, _ in previous)
        report_only = sum(
            rank == 5 and item.get("section") in ("Report only", "Unverified links")
            for rank, item in previous
        )
        reviews = len(previous) - matches - report_only
        sections.append(
            f"🤖 <b>Previously Notified</b>\n• Matching positions: {matches}\n• Positions for review: {reviews}\n• Report only: {report_only}"
        )
    if quiet:
        sections.append(
            f"📋 <b>Report only</b>\n• New or updated positions: {len(quiet)}"
        )
    repo = os.getenv("GITHUB_REPOSITORY", "Anyaleef/job-hunting-monitor")
    run = os.getenv("GITHUB_RUN_ID")
    path = f"runs/{run}" if run else "workflows/daily.yml"
    link = f"https://github.com/{repo}/actions/{path}"
    sections.append(
        f'<a href="{escape(link)}">View full report</a>'
        if run
        else "View the full report in report.md"
    )
    return "\n\n".join(sections)


def deliver(pending, send, today, errors):
    review, previous, quiet = [], [], []
    position = 0
    for rank, item, text in sorted(pending, key=lambda row: row[0]):
        if item.get("sent"):
            previous.append((rank, item))
        elif text is None:
            quiet.append(item)
        elif rank == 5:
            review.append((item, text))
        else:
            try:
                position += 1
                send(numbered(text, position))
                item["sent"] = True
                item["shown_date"] = today
            except Exception:
                errors.append("Telegram delivery failed for " + item["url"])
    if review:
        try:
            send_digest(review, send, today)
        except Exception:
            errors.append("Telegram manual review delivery failed")
    if previous or quiet:
        try:
            send(report_summary(previous, quiet))
        except Exception:
            errors.append("Telegram report link delivery failed")
        else:
            for _, item in previous:
                item["shown_date"] = today
            for item in quiet:
                item["sent"] = True
                item["shown_date"] = today


def failure_message(details, run):
    if len(details) > 1550:
        details = details[:1550].rsplit("\n", 1)[0] + "\nMore details in the report."
    notes = "\n".join("• " + escape(line) for line in details.splitlines())
    return f'🔴 <b>Job monitor failed or incomplete</b>\n{notes}\n<a href="{escape(run)}">View workflow run</a>'


if __name__ == "__main__":
    path = Path(os.environ["RUNNER_TEMP"], "job-errors.txt")
    details = (
        path.read_text(encoding="utf8")
        if path.exists()
        else "Check the workflow steps. Remaining count unknown."
    )
    run = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    try:
        notify(failure_message(details, run))
    except Exception:
        raise SystemExit(
            "Failure alert could not be delivered. Check Telegram configuration."
        )
