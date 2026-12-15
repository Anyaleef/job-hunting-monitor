# Job Hunting Monitor

Tower Semiconductor is checked automatically. Flex and Rafael are reminder-only. Check the [latest Actions run](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/daily.yml) for coverage and results. A red run can still have useful results. An empty or failed source never closes existing jobs.

## How to read the report

- Strong means 1–3 workdays per week in the preferred region with no detected study minimum of a year or more.
- Potential means at least 12 but fewer than 18 months of study requested. Borderline means 18 months or a longer preference. Check actual enrollment dates before applying. A required minimum over 18 months excludes the listing. A semester counts as six months.
- Explicit part-time jobs without a weekly day count can trigger a Potential or Borderline alert. Confirm that 1–3 days work before applying. Student status alone does not establish part-time availability.
- Review includes unknown employment type, ranges like 3–4 days, unrecognized locations and possible qualification gaps. New, updated and reopened review items appear in a separate Telegram digest with direct links. Explicit full-time-only jobs and minimums above three days are excluded.
- An Industrial Engineering mention in either language bypasses the title filter. Verify degree eligibility manually. Rules can miss uncommon phrasing and do not assess your CV.

Edit profile.toml for fields, locations and limits. The first successful scan records the baseline. Two separate complete days of absence mark a job closed. A changed description or reopened job can trigger a fresh alert. History is in state.json on main.

## Operation

Runs at 05:17 UTC (07:17 winter, 08:17 summer in Israel), subject to Actions delays. Use Actions → Daily job monitor → Run workflow for a manual check.

Optional Telegram delivery uses [Actions repository secrets](https://github.com/Anyaleef/job-hunting-monitor/settings/secrets/actions). Create a bot with @BotFather, open a private chat and send /start. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to the bot token and your personal chat ID. Never commit credentials. The first run with both secrets sends current qualifying matches. Eligible matches arrive individually. Long digests split into multiple messages. Delivery may repeat if a workflow stops before saving state.

For a local check use Python 3.12 and curl in a clean checkout without Telegram variables.

    pip install -r requirements.txt
    python -m unittest
    python monitor.py

Read report.md locally. The monitor exits nonzero for incomplete scans. Rafael and Flex remain disabled in SOURCES. Verify coverage against the official sites before relying on these connectors.


## Incomplete scans

Tower continues after individual detail failures. The failure step sends a separate Telegram alert with a count and links for known misses. If the listing page fails, the total is unknown. Check the linked Actions report for the full list. Unchanged review items stay in the report without repeat alerts. A paused source is not a new failure.

The alert depends on a running GitHub runner, a successful checkout and working Telegram credentials. It cannot detect a workflow that never starts.

## Daily careers reminder and workload

The first configured run each Israel calendar day sends a separate Telegram reminder linking to Flex Israel and Rafael. Successful delivery records the date in state.json. Manual reruns use the same date check. Automatic Flex collection is paused. Previous Flex links remain in history. Manual review digests continue for active sources.

The keyword filter accepts an Industrial Engineering mention in the title or description regardless of job title. Preferred location aliases in profile.toml are matched as words after normalizing punctuation and common Kiryat variants.

Employment percentages describe workload. With no explicit workdays, up to 60% counts as a potential match, above 60% goes to review and a 100% requirement is excluded. Explicit weekly attendance overrides estimates. Four or more required days are always excluded when recognized. A percentage alone never establishes how many days you must attend. Review other eligibility requirements separately.

## Telegram layout

Each scan numbers individual alerts consecutively from 1, best matches first. The order is 🥰 Strong, 😊 Potential, 🧐 Potential with a percentage and 🫪 Borderline. The 😶‍🌫️ Manual review and 🤖 Previously Notified sections each start their own list and omit numbers for a single position. Tap the job title for its listing.

🤖 Previously Notified collects still-open, unchanged listings once per Israel calendar day. Only listings actually seen in the current scan qualify. Updated or reopened positions return to regular alerts. 🔴 indicates a workflow failure or incomplete scan.
