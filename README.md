# Job Hunting Monitor

![Status](https://img.shields.io/badge/status-active-brightgreen)
![Use](https://img.shields.io/badge/use-personal%20only-orange)

A personal Telegram bot that checks Israeli career pages for part-time jobs, ranks openings using Hebrew and English keywords, and sends a Sunday reminder for sites that need a manual check.

## Coverage and schedule

**32 employers** · 11 daily checks · 21 Sunday links

| Employer | Schedule | Coverage |
| --- | --- | --- |
| [ADAMA](https://careers.adama.com/search/?q=&locationsearch=Israel) | Daily | Israel-filtered results across all pages. |
| [Amazon](https://www.amazon.jobs/en/search?country=ISR) | Daily | Israeli postings, including basic and preferred qualifications. |
| [Amdocs](https://jobs.amdocs.com/careers?location=Israel) | Daily | Israel results with job descriptions. |
| [Apple](https://jobs.apple.com/en-il/search?location=israel-ISR) | Daily | Israel search. Standard schedules of 40+ hours are screened out from the index except for student, internship or part-time wording. Other roles use detail pages. |
| [Elbit Systems](https://elbitsystemscareer.com/jobs/) | Daily | All public Israeli job cards, including Cyclone. Counts are checked against the rendered index. |
| [Google](https://www.google.com/about/careers/applications/jobs/results/?location=Israel) | Daily | Israel search and qualifications from individual postings. |
| [IBM](https://www.ibm.com/us-en/careers/search?field_keyword_05%5B0%5D=Israel) | Daily | Rendered Israel search and job descriptions. |
| [Israel Electric Corporation](https://careers.iec.co.il/) | Daily | Hebrew job cards and direct application links. |
| [Mobileye](https://careers.mobileye.com/jobs) | Daily | Israeli locations on the global job board. |
| [monday.com](https://monday.com/careers/) | Daily | Israel listings across the global results. |
| [Tower](https://careers.towersemi.com/search-jobs/) | Daily | Israeli vacancies and descriptions. |
| [Applied Materials](https://amat.wd1.myworkdayjobs.com/en-US/External?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Broadcom](https://broadcom.wd1.myworkdayjobs.com/en-US/External_Career?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Check Point](https://careers.checkpoint.com/index.php?a=search&fa%5B%5D=country_ss%3AIsrael&module=cpcareers&q=&sort=) | Sunday | Access was denied or verification was requested. |
| [Flex](https://flextronics.wd1.myworkdayjobs.com/en-US/Careers?Location_Country=084562884af243748dad7c84c304d89a) | Sunday | The listing page loads intermittently and detail pages request verification. |
| [GE HealthCare](https://gehc.wd5.myworkdayjobs.com/en-US/GEHC_ExternalSite?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [IAI](https://jobs.iai.co.il/) | Sunday | Access was denied or verification was requested. |
| [Intel](https://intel.wd1.myworkdayjobs.com/en-US/External?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Jabil](https://jabil.wd5.myworkdayjobs.com/en-US/Jabil_Careers?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [KLA](https://kla.wd1.myworkdayjobs.com/en-US/Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Marvell](https://marvell.wd1.myworkdayjobs.com/en-US/MarvellCareers?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Medtronic](https://medtronic.wd1.myworkdayjobs.com/en-US/MedtronicCareers?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Microsoft](https://apply.careers.microsoft.com/careers?location=Israel) | Sunday | Search requests were rate limited during testing. |
| [NVIDIA](https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Philips](https://philips.wd3.myworkdayjobs.com/en-US/jobs-and-careers?q=Israel) | Sunday | Workday checks encountered verification or unreliable country filtering. Select Israel on the board. |
| [Plasan](https://career.plasan.com/) | Sunday | Access was denied or verification was requested. |
| [Plus500](https://careers.plus500.com/) | Sunday | Access was denied or verification was requested. |
| [Qualcomm](https://careers.qualcomm.com/careers?location=Israel) | Sunday | The search returned a rate limit during full retrieval. |
| [Rafael](https://career.rafael.co.il/) | Sunday | The site denied access to the hosted runner. |
| [SAP](https://careers.sap.com/go/SAP-Jobs-in-Israel/851401/) | Sunday | Israel category returned no postings during verification. Check the main search as well. |
| [Wix](https://careers.wix.com/) | Sunday | Job links loaded but the description test timed out. |
| [ZIM](https://www.zim.com/careers/job-opportunities?location=IL) | Sunday | Access was denied or verification was requested. |

[GitHub Actions](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/daily.yml) schedules the scan for 05:17 UTC each day, around 07:17 in winter or 08:17 in summer in Israel. Actual start times can vary. The first successful reminder delivery on Sunday in Jerusalem time covers all Sunday links in one Telegram message. Reruns use the saved date to avoid sending it twice. The daily scan and review messages run independently of this reminder.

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
| 👀 Weekly job check reminder | One Sunday message links to all 21 manual employers. |
| 🔴 Job monitor failed or incomplete | Known missed jobs include a count and links. If the index fails, the remaining count is unknown. |

Manual review and Previously Notified each have their own numbering, omitted for a single position. Long digests split across messages. Excluded jobs do not trigger alerts.

## Reliability and history

[The monitor](monitor.py) saves job IDs, change fingerprints and delivery history in [state.json](state.json). Two complete scans on separate days without a listing mark it closed. A later return triggers a reopened alert. Failed scans do not count toward closure.

Employers run independently. The monitor keeps successful results when a different employer fails. Repeated detail failures stop further requests to that source and flag unchecked links. The workflow saves partial progress and sends a failure alert with a link to the run. A run that never starts cannot alert, and delivery depends on working Telegram credentials. An interruption before history is saved can cause repeat messages.

## Running and testing

- Use **Actions → Daily job monitor → Run workflow** to scan manually. Changes to Python files, the profile, dependencies or the daily workflow also trigger a scan.
- Store `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in GitHub Actions repository secrets. Keep credentials out of tracked files. Start a private chat with the bot before testing.
- Run [Test Telegram](https://github.com/Anyaleef/job-hunting-monitor/actions/workflows/test-telegram.yml) manually to verify delivery. This check expects the configured personal bot and a private chat.

For local testing, use Python 3.12 and curl in a clean checkout with both Telegram variables unset.

```bash
python -m pip install -r requirements.txt
python -m playwright install --only-shell chromium
python -m unittest
python monitor.py
```

The local scan writes a report to `report.md` and updates `state.json`. In GitHub Actions, open the run summary for results.

The employer directory lives in [employers.py](employers.py). The enabled collectors in [sources.py](sources.py) determine which employers are scanned. All other directory entries go into the Sunday reminder. A listing that is missing from the employer’s public index cannot be detected.
