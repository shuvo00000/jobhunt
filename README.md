# Jobhunt

A personal, dependency-free job-search assistant for UK graduate and junior software roles. It finds adverts, filters mismatches, saves a history, optionally scores roles with Anthropic, and writes a daily Markdown digest.

It does **not** apply to jobs, submit forms, or email anyone unless you explicitly invoke `--email` after configuring SMTP.

## What it includes

- Adzuna and Reed searches for UK jobs
- Optional Greenhouse and Lever public-board fetchers
- Rule-based filtering for seniority, security clearance, sponsorship, and experience requirements
- SQLite storage so previously seen adverts are not repeated
- Optional Anthropic scoring and truthful cover-letter drafts
- Application status tracking and reports
- Optional SMTP delivery of the digest
- Windows and Linux scheduling instructions
- No third-party Python packages

## Requirements

- Python 3.9 or later
- An Adzuna key, a Reed key, or public Greenhouse/Lever board identifiers for live searches
- An Anthropic key only for AI scoring and cover-letter drafts

## First run

1. Install Python, then confirm it is available:

   ```powershell
   py --version
   ```

2. Copy the environment template and add credentials:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Replace the template in `profile.md` with your accurate background. Do not exaggerate: it is used as AI context.

4. Confirm the pipeline without sending network requests or using AI:

   ```powershell
   py jobhunt.py --demo --no-llm
   ```

   On Linux/macOS use `python3` in place of `py`.

5. Run a live, unscored search:

   ```powershell
   py jobhunt.py --no-llm
   ```

6. Once that works, remove `--no-llm` to score up to 20 roles with Anthropic.

## Daily use

```powershell
# Search, filter, score, and write digests/YYYY-MM-DD.md
py jobhunt.py

# Mark a saved application. Use the full UID listed in the digest or database.
py jobhunt.py --applied adzuna:123456

# Update other states: new, applied, interview, rejected, offer, archived
py jobhunt.py --set-status adzuna:123456 interview

# View totals by application status
py jobhunt.py --report

# Create a draft for a tracked role. Review and personalize it before using it.
py jobhunt.py --draft adzuna:123456

# Send the current digest only when SMTP is configured in .env
py jobhunt.py --email
```

`--limit N` caps the number of new jobs sent to the AI in a run. It does not discard the other roles; they remain in the digest as unscored.

## Configure sources

Add one or more of these to `.env`:

| Source | Required setting | Notes |
| --- | --- | --- |
| Adzuna | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | UK aggregate search |
| Reed | `REED_API_KEY` | UK aggregate search |
| Greenhouse | `GREENHOUSE_BOARDS=company1,company2` | Public boards only; each value is a board token |
| Lever | `LEVER_SITES=company1,company2` | Public boards only; each value is a site name |

Greenhouse and Lever board names are employer-specific. Add companies you want to follow; the tool does not guess them.

## Filters and privacy

The defaults target London-based graduate and junior positions. Adjust `SEARCH_TERMS`, `LOCATION`, `DISTANCE_MILES`, and `MAX_DAYS_OLD` in `.env` as needed. For more precise exclusions, edit the two default lists near the top of `jobhunt.py`.

Do not commit `.env`, `jobs.db`, `digests/`, or `cover_letters/`; `.gitignore` already excludes them. Use an email-provider app password for SMTP.

## Scheduling

### Windows Task Scheduler

1. Open **Task Scheduler** and choose **Create Basic Task**.
2. Name it `Jobhunt daily`; choose **Daily**, then set a morning time.
3. Choose **Start a program**.
4. Program/script: the full path to `py.exe` (or `python.exe`).
5. Add arguments: `jobhunt.py`.
6. Start in: the full path of this project folder.
7. Open the task's properties and choose “Run whether user is logged on or not” only if you are comfortable storing the required Windows credential. Otherwise, leave the normal interactive setting.

First run the command manually to make sure it works. You can change the Trigger to weekdays in the task's advanced settings.

### Linux/macOS cron

```cron
0 8 * * 1-5 cd /absolute/path/to/jobhunt && /usr/bin/python3 jobhunt.py >> run.log 2>&1
```

## Tests

The included tests use Python's built-in `unittest`:

```powershell
py -m unittest discover -s tests -v
```

## Limitations

- Aggregator results can overlap; the database deduplicates by source ID, not by matching two differently sourced postings.
- A rule filter cannot reliably infer every sponsorship or clearance condition. Review the advert before applying.
- AI scores and cover-letter drafts are suggestions, not evidence that you qualify.
- API availability and terms are controlled by the providers and may change.
