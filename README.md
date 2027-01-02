# Job Hunting Monitor

![Status](https://img.shields.io/badge/status-active-brightgreen) ![Use](https://img.shields.io/badge/use-personal%20only-blue)

A personal Python bot that checks official career pages in Israel and sends job alerts through Telegram.

> [!CAUTION]
> **For personal use only.** This is an independent, unofficial project. It is not affiliated with or endorsed by the employers it monitors.

## Why I built this

I kept opening the same career pages and trying to remember which jobs I’d already seen. I built this bot to spot new openings, track changes to existing listings and remind me when I need to check a site myself.

## Telegram notifications

| Alert | When the bot sends it |
| --- | --- |
| (🥰) Strong · (😊) Potential · (🧐) %-based · (🫪) Borderline | Each active match gets its own daily message with a direct link. A same-day rerun skips unchanged matches. |
| 😶‍🌫️ Manual review | A separate daily digest links to openings worth checking individually. |
| 🤖 Previously Notified | This label marks unchanged positions in the individual alerts and review digest. |
| 📋 Report only | A separate link appears only when the report has new or reopened listings to flag. The full report is always available in the run summary. |
| 👀 Weekly job check reminder | Every Sunday, the bot reminds me to check selected career pages it can’t monitor automatically. The first Sunday of each month includes a separate monthly list. |
| 🔴 Failed or incomplete check | Each affected employer triggers one alert per day. A successful check resets the alert. The full details stay in the run summary. |

Individual alerts start at #1, with the best matches first. The manual review digest numbers positions only when there’s more than one.

## Automation

GitHub Actions runs the monitor every morning **around 7–8 AM Israel time**. The actual start time can vary. Runs on the same branch take turns, and a successful Sunday reminder is recorded to prevent duplicates that day.

Code pushes run tests and preview live results without sending Telegram messages or writing job history. Scheduled and manually started runs send notifications.

### Manual runs

Open the workflow, select **Run workflow**, and choose the default branch.

| Workflow | What happens |
| --- | --- |
| [Daily job monitor](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/daily.yml) | Checks live openings, sends any pending notifications and saves the results. Open the run summary to review the listings. |
| [Test Telegram](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/test-telegram.yml) | Sends one connection test to the configured private chat. Job history stays unchanged. |
| [Check public Workday boards](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/workday.yml) | Tests public search pages and samples job descriptions. See the run summary for each employer. This check leaves Telegram and job history untouched. |

## How it works

1. The monitor reads public job listings from the [employer directory](EMPLOYERS.md). It uses Chromium for pages that load jobs through JavaScript.
2. It compares each posting with the previous check and prepares the Telegram messages.
3. GitHub Actions saves the updated history in `state.json` for the next run.

When an employer check fails or returns incomplete results, the bot retries that employer after 10 seconds and again after another 30 seconds. The workflow log records each failed attempt. If all three attempts fail, the bot keeps the most complete results it received and reports the problem.

The bot saves the latest complete Israel Electric Corporation job cards in `state.json`. If the site denies a repeat check with HTTP 403, the report identifies the earlier results used that day. After midnight in Israel, the bot requires a fresh check. If IEC blocks access and no same-day result exists, the report marks IEC as unscanned. The bot keeps trying daily and adds a link to the Sunday reminder while access is blocked.

A listing must be absent from two complete checks on separate days before the bot treats it as closed. A failed check leaves missing listings unconfirmed. Results from other employers are still saved.

## Configuration

Store credentials under **Settings → Secrets and variables → Actions**. Local runs use environment variables with the same names.

| Name | Purpose |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Authenticates the bot with Telegram. |
| `TELEGRAM_CHAT_ID` | Identifies the private chat for notifications. |

Open the bot in Telegram and tap **Start** before testing delivery. Keep credentials out of tracked files.

## Running locally

Use Python 3.12 and curl. Leave both Telegram variables unset to check live listings without sending messages.

```bash
python -m pip install -r requirements.txt
python -m playwright install --only-shell chromium
python -m unittest
python monitor.py
```

The live check writes `report.md` and updates the local `state.json`. The unit tests run without contacting employers or Telegram.

## Project structure

```text
job-hunting-monitor/
├── monitor.py
├── alerts.py
├── employers.py
├── sources.py
├── collectors.py
├── browser_jobs.py
├── match.py
├── profile.toml
├── state.json
├── test_monitor.py
├── test_sources.py
├── requirements.txt
├── EMPLOYERS.md
├── README.md
└── .github/
    ├── workday_probe.py
    └── workflows/
        ├── daily.yml
        ├── test-telegram.yml
        └── workday.yml
```

## Limitations

Changes to a career page or access restrictions can interrupt a scan. The bot can only report openings it can read. A workflow that never starts cannot send a failure alert, and a Telegram outage can prevent delivery.

## Third-party materials

Employer names, trademarks and job descriptions belong to their respective owners.
