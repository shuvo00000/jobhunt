# Jobhunt

[![tests](https://github.com/shuvo00000/jobhunt/actions/workflows/tests.yml/badge.svg)](https://github.com/shuvo00000/jobhunt/actions/workflows/tests.yml)

A command line tool that finds UK graduate software jobs and answers the question most job boards leave open: **will this employer sponsor a visa?**

It searches Adzuna, Reed, Greenhouse and Lever, reads what each advert says about sponsorship, checks the employer against the Home Office sponsor register, and writes a daily digest. It then tracks what happens to each application. It uses only the Python standard library, and it never applies to a job for you.

## Try it in one minute

No keys or accounts needed:

```
git clone https://github.com/shuvo00000/jobhunt.git
cd jobhunt
python jobhunt.py --demo
```

Open `digests/demo.md`. Each job looks like this:

```
### Graduate Software Engineer at Northbank Technology (not scored)

- London, EC2 | posted 2026-09-10 | demo
- Sponsorship: offered. "We sponsor Skilled Worker visas for the right candidates."
- Sponsor register: listed as Northbank Technology Limited.
```

## The problem it solves

Version 1 hid adverts containing three phrases, such as "unable to sponsor". Everything else looked fine in the digest. That failed silently in two ways:

1. **Wording.** "We cannot sponsor visas" was not one of the three phrases, so those jobs were shown as if they were fine.
2. **Missing text.** Adzuna only returns the start of each advert. A filter that finds nothing in half an advert has proved nothing.

Version 2 changes the approach:

- An advert is labelled **offers**, **refuses**, **doubtful** or **unclear**, with the sentence that decided it.
- Silence is reported as "not mentioned", never as a pass.
- For Reed, the full advert is fetched before deciding. For Adzuna, the digest says the text is cut short.
- The employer is looked up on the [register of licensed sponsors](https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers), because an employer with no licence cannot sponsor anyone.
- Hidden jobs are listed at the end of the digest with the reason, so a rule that is too strict gets noticed.

### Does it work?

`evals/sponsorship_cases.json` holds 114 labelled snippets of advert wording. They were written in three batches, and the rules were adjusted after each one. The fair test is the last batch, scored **before** the rules had been adjusted to it:

| Third batch, first try (34 cases) | Version 1 | Version 2 |
| --- | --- | --- |
| Correct label | 11 | 26 |
| Refusals caught | 1 of 14 | 12 of 14 |
| Offers recognised | 0 of 8 | 5 of 8 |
| Jobs hidden by mistake | 0 | 1 |

After adjusting to all three batches it scores 109 of 114, and the tests stop that from slipping. Expect new wording to score closer to the table. The snippets are written to resemble adverts, not copied from them, so real adverts are the next thing to add.

```
python evals/run_eval.py --misses
```

## Setup

You need Python 3.9 or later. On Windows, use `py` in place of `python`.

1. Copy `.env.example` to `.env` and add at least one source:

   | Source | Setting | What you get |
   | --- | --- | --- |
   | [Adzuna](https://developer.adzuna.com/) | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Wide UK search, start of each advert only |
   | [Reed](https://www.reed.co.uk/developers/jobseeker) | `REED_API_KEY` | UK search, full adverts |
   | Greenhouse | `GREENHOUSE_BOARDS=monzo` | One company's board, no key needed |
   | Lever | `LEVER_SITES=name` | One company's board, no key needed |

2. Run a search without AI: `python jobhunt.py --no-llm`
3. For AI scoring, copy `profile.example.md` to `profile.md`, describe yourself honestly, add `ANTHROPIC_API_KEY`, and run `python jobhunt.py`.

The sponsor register (about 10 MB) is downloaded on the first run and refreshed weekly.

## Daily use

```
python jobhunt.py                              search, filter, score, write today's digest
python jobhunt.py --email                      the same, and email the digest

python jobhunt.py --list                       new jobs
python jobhunt.py --list filtered              hidden jobs and why
python jobhunt.py --show 123456                one job in full
python jobhunt.py --applied 123456             mark it as applied
python jobhunt.py --set-status 123456 interview
python jobhunt.py --note 123456 "Call on Tuesday with Sam"
python jobhunt.py --report                     totals, interview rate, overdue replies

python jobhunt.py --check-company "Monzo"      look up any employer
python jobhunt.py --draft 123456               draft a cover letter
```

A job's UID looks like `reed:123456`. Any part of it that is unique will do.

## Settings

All of these go in `.env`. The full list is in `.env.example`.

| Setting | Default | Meaning |
| --- | --- | --- |
| `SEARCH_TERMS` | four graduate and junior searches | Comma separated |
| `LOCATION`, `DISTANCE_MILES` | London, 25 | Search area |
| `MAX_DAYS_OLD` | 7 | Ignore older adverts on Adzuna and Reed |
| `NEED_SPONSORSHIP` | yes | Set to `no` to stop hiding and labelling by sponsorship |
| `MAX_YEARS_EXPERIENCE` | 4 | Hide adverts asking for more than this |
| `FOLLOW_UP_DAYS` | 14 | Remind you about applications with no reply |

## Run it every morning

**Windows:** open Task Scheduler and choose Create Basic Task, then Daily. For the program, use the full path to `py.exe`. For the arguments, use `jobhunt.py`. For "Start in", use this folder.

**Linux and macOS:**

```
0 8 * * 1-5 cd /path/to/jobhunt && python3 jobhunt.py >> run.log 2>&1
```

## How the code is organised

`jobhunt.py` is the command line. Each file in `jobhunt_core/` does one job: `sources`, `rules`, `register`, `storage`, `ai`, `digest`, plus the helpers `net`, `text` and `config`. [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) follows one advert through all of them.

```
python -m unittest discover -s tests -t .
```

The tests run the real command line against fake job boards, so they need no keys and no internet.

## Limits

- The rules read wording, not intent. Read the advert before you apply, and before you give up on it.
- "Not found" on the register can mean the employer is listed under its legal name. "Licensed" does not mean this particular role will be sponsored.
- A recruiter's own licence says nothing about the employer it is hiring for, so recruiters are flagged. The check is based on the company name, so it will miss some.
- With scoring on, your `profile.md` and the advert text are sent to Anthropic. Without a key, nothing about you leaves your computer.
- AI scores and drafts are suggestions. Check every claim in a draft before you send it.
