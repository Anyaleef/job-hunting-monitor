# Job Hunting Monitor

![Status](https://img.shields.io/badge/status-active-brightgreen)
![Use](https://img.shields.io/badge/use-personal%20only-orange)

A personal Telegram bot that checks Israeli career pages for part-time jobs, ranks openings using Hebrew and English keywords, and sends a Sunday reminder for sites that need a manual check.

## Coverage and schedule

| Employer | Schedule | What the bot does |
| --- | --- | --- |
| [Tower Semiconductor](https://careers.towersemi.com/search-jobs/) | Daily | Reads Israeli listings and checks each job description against the search profile. |
| [Flex Israel](https://flextronics.wd1.myworkdayjobs.com/en-US/Careers?Location_Country=084562884af243748dad7c84c304d89a) | Sunday | Links to Israeli openings. Workday verification prevented reliable access to job descriptions. |
| [Rafael](https://career.rafael.co.il/) | Sunday | Links to the careers page. The site denied access from the GitHub runner. |

[GitHub Actions](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/daily.yml) schedules the scan for 05:17 UTC each day, around 07:17 in winter or 08:17 in summer in Israel. Actual start times can vary. The first successful reminder delivery on Sunday in Jerusalem time covers **both Flex and Rafael**. Reruns use the saved date to avoid sending it twice. The daily scan and review messages run independently of this reminder.

## Matching rules

Edit [profile.toml](profile.toml) to change search terms, location aliases or availability limits. Matching uses [keyword rules](match.py) without AI or CV scoring.

- **Field of study.** A recognized Industrial Engineering mention anywhere in the title or description qualifies a job for consideration, even with an unfamiliar title. A matching job-title keyword also qualifies it.
- **Availability.** The target is 1–3 workdays a week. Full-time-only roles and recognized minimums above three days are excluded. A 3–4 day range goes to manual review. Explicit part-time roles can trigger an alert even when the days are missing.
- **Workload.** Without a day count, up to 60% can qualify as a potential match. Higher percentages go to review, and a required 100% is excluded. A 50% job can still require five short days, so confirm attendance.
- **Remaining studies.** One semester counts as six months. A required minimum above 18 months excludes a listing. A longer preference can still qualify as borderline.
- **Location.** The profile covers Haifa and nearby areas with Hebrew and English spelling variants. Unrecognized locations go to review. The bot does not calculate commute times.

## Telegram messages

New, updated and reopened matches arrive individually, numbered from **1** in best-match order. Each message has a bold heading, a linked job title and bullet points explaining the match.

| Message | Meaning |
| --- | --- |
| 🥰 Strong | The stated days fit and the bot found no study minimum of a year or more. |
| 😊 Potential | The posting requests 12 to under 18 months of study, or the part-time schedule needs confirmation. |
| 🧐 Potential · Percentage-based | A potential match includes a recognized workload percentage. |
| 🫪 Borderline | The posting requests 18 months of study or expresses a longer preference. |
| 😶‍🌫️ Manual review | Check unclear schedules, location or qualification requirements in a separate digest. |
| 🤖 Previously Notified | Unchanged openings seen again in the current scan appear once per Israel calendar day. |
| 👀 Weekly job check reminder | One Sunday message links to Flex and Rafael. |
| 🔴 Job monitor failed or incomplete | Known missed jobs include a count and links. If the index fails, the remaining count is unknown. |

Manual review and Previously Notified each have their own numbering, omitted for a single position. Long digests split across messages. Excluded jobs do not trigger alerts.

## Reliability and history

[The monitor](monitor.py) saves job IDs, change fingerprints and delivery history in [state.json](state.json). Two complete scans on separate days without a listing mark it closed. A later return triggers a reopened alert. Failed scans do not count toward closure.

A failed description does not stop the remaining Tower checks. The workflow saves partial progress and sends a failure alert with a link to the run. A run that never starts cannot alert, and delivery depends on working Telegram credentials. An interruption before history is saved can cause repeat messages.

## Running and testing

- Use **Actions → Daily job monitor → Run workflow** to scan manually. Changes to Python files, the profile, dependencies or the daily workflow also trigger a scan.
- Store `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in GitHub Actions repository secrets. Keep credentials out of tracked files. Start a private chat with the bot before testing.
- Run [Test Telegram](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/test-telegram.yml) manually to verify delivery. This check expects the configured personal bot and a private chat.

For local testing, use Python 3.12 and curl in a clean checkout with both Telegram variables unset.

```bash
python -m pip install -r requirements.txt
python -m unittest
python monitor.py
```

The local scan writes a report to `report.md` and updates `state.json`. In GitHub Actions, open the run summary for results.
