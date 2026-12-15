import json, os, urllib.request
from pathlib import Path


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


def send_digest(pending, send):
    header = f"Manual review · {len(pending)} new or updated positions"
    batch = []

    def flush():
        send(header + "\n\n" + "\n\n".join(text for _, text in batch))
        for item, _ in batch:
            item["sent"] = True

    for item, text in pending:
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


def failure_message(details, run):
    if len(details) > 1550:
        details = details[:1550].rsplit("\n", 1)[0] + "\nMore details in the report."
    return f"Job monitor failed or incomplete\n{details}\n{run}"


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
