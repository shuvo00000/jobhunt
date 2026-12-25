# JobHunt

![JobHunt: UK graduate jobs, with sponsorship checked](docs/images/banner.png)

[![tests](https://github.com/shuvo00000/jobhunt/actions/workflows/tests.yml/badge.svg)](https://github.com/shuvo00000/jobhunt/actions/workflows/tests.yml)

JobHunt finds UK graduate and early-career technical jobs, and answers the question most job boards leave open: **will this employer sponsor a visa?**

It searches Adzuna, Reed, Greenhouse and Lever, reads what each advert says about sponsorship, and checks the employer against the Home Office sponsor register. It compares each job with your profile, helps you write the application, and tracks what happens next. There is a web application, and a command line that uses only the Python standard library.

## The web application

JobHunt runs in your browser, on your own computer, and stores everything there. It uses the same engine and the same `jobs.db` as the command line, so a stage you set in one shows in the other.

| | |
| --- | --- |
| **Discover** | Search Greenhouse, Lever, Adzuna and Reed. See why any job was hidden |
| **Match** | A score out of 100 from plain rules, with the evidence for every point |
| **Sponsorship** | The deciding sentence, the Home Office register, the confidence and the date |
| **Applications** | A board or a list, with dates, contacts, notes, follow-ups and a timeline. Paste an employer's email to update the right one |
| **CV and letters** | Upload your CV to fill in your profile. Draft a CV or letter for one job, and download it as Word or PDF |
| **Automation** | Seven agents search, check, suggest and draft on a schedule. They ask before they change anything |
| **Assistant** | Ask "which jobs suit me best?" or "remind me to call Sam on Friday" |
| **Interviews** | Practice for one job, with feedback on each answer |
| **Analytics** | What your applications say, which skills to learn next, and what to do this week |

JobHunt never applies for a job, sends an email or contacts anyone.

![A job with its match score, the evidence for each part, and an AI review](docs/images/job.png)

| | |
| --- | --- |
| ![The overview, with suggestions waiting for an answer](docs/images/overview.png) | ![The application board](docs/images/applications.png) |
| **Overview.** What is new, what is due, and what the agents suggest | **Applications.** Drag a card, and every move is recorded |
| ![The Automation Centre](docs/images/automation.png) | ![Feedback on an interview answer](docs/images/interview.png) |
| **Automation.** Agents work on a schedule and ask before they change anything | **Interview practice.** Feedback on what you covered and what you left out |
| ![The assistant](docs/images/assistant.png) | ![Analytics](docs/images/analytics.png) |
| **Assistant.** Answers come from your own data | **Analytics.** How far applications got, and what to do this week |

<sub>The person, the companies and the jobs in these pictures are invented.</sub>

### Install (Windows)

You need [Python 3.10 or later](https://www.python.org/downloads/) and [Node.js 22 or later](https://nodejs.org/). Then double-click `setup.cmd`, or run it from a terminal:

```
.\setup.cmd
```

Double-click `start-jobhunt.cmd` to start it in the background, and open <http://127.0.0.1:8000>. The first page guides you through the rest. To see what it does in a terminal instead, run `.venv\Scripts\python -m backend`.

You can search without any key: pick companies in the setup guide. Adzuna and Reed search everywhere, and need a free key in `.env`.

### Install (Linux and macOS)

```
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
.venv/bin/python -m backend
```

### Work on the code

Run these two in separate terminals and open <http://localhost:5173>. The API is described at <http://127.0.0.1:8000/docs>.

```
.venv\Scripts\python -m backend --reload
frontend\npmw run dev
```

### Automation

Seven agents share the work: discovery, sponsorship, analysis, preparation, application management, interviews and strategy. Each has its own short list of tools and cannot use any other. They never apply for a job or send anything. When one wants to shortlist a job or plan a follow-up, it asks on the Automation Centre page, and nothing happens until you answer.

A schedule called "Morning search" is there from the start, switched off. Schedules run while JobHunt is running, with or without a browser open. If the computer was off at the time, the run is done once when JobHunt next starts.

To start JobHunt in the background without a window, double-click `start-jobhunt.cmd`. To have that happen whenever you log in to Windows, press Windows+R, type `shell:startup`, and put a shortcut to `start-jobhunt.cmd` in the folder that opens. Messages go to `data/jobhunt.log`. To stop it, end `pythonw.exe` in Task Manager.

### Backups and problems

One backup is made each day while JobHunt runs, and Settings can make and download more. To put one back, close JobHunt and run `.venv\Scripts\python -m backend.restore data\backups\NAME.zip`. What you had before is kept in `data/backups`. Settings also lists errors that happened, for a bug report.

### AI (optional)

Everything above works without AI except the written review and open questions to the assistant. With a model, drafts can also be reworded, and interview answers get a comment. To turn that on for free, install [Ollama](https://ollama.com) and download a model:

```
ollama pull llama3.1:8b
```

That model is 4.6 GB and wants 16 GB of memory. JobHunt finds it by itself, and uses the largest model you have. It runs on your computer and nothing is sent anywhere. On a laptop without a graphics card a review or a letter takes about a minute. If you have Intel integrated graphics, setting `OLLAMA_VULKAN=1` and `OLLAMA_IGPU_ENABLE=1` for Ollama made it a quarter to a third faster here. To use the Anthropic API instead, set `AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env`: each review is a paid request, and your profile (without your name and contact details) and the advert are sent to Anthropic. A key on its own changes nothing in the browser.

**How it is kept honest.** Rules decide what you match and what is missing, and the model only explains. It never changes the match score. When it rewords your CV, each line is compared with the line it came from, and one that adds a word with a meaning of its own is refused. A sentence in a letter is removed if it claims a skill, number or name that is not in your profile, or describes you with the advert's words. You still have to read it: nothing can be downloaded until you approve it. Your uploaded CV is read by rules and never sent to a model.

The server only accepts connections from this computer, because there is no login. An existing `jobs.db` is copied to `data/backups/` before it is upgraded. Set `JOBHUNT_DB` to use a different database file.

## The command line

Try it in one minute, with no keys or accounts:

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

The web application is in `backend/` (FastAPI, SQLAlchemy, Alembic) and `frontend/` (React, TypeScript, Vite, Tailwind, shadcn/ui).

```
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
.venv\Scripts\python -m pytest backend
.venv\Scripts\python -m ruff check .
frontend\npmw run test
frontend\npmw run e2e
```

The end-to-end tests use the built interface, a temporary database, and the copy of Edge that comes with Windows. They also check every page for accessibility problems.

| Document | About |
| --- | --- |
| [ASSESSMENT.md](docs/ASSESSMENT.md) | The structure, and what the project was before |
| [DEVLOG.md](docs/DEVLOG.md) | What was done in each phase, why, and what testing found |
| [SECURITY.md](docs/SECURITY.md) | What is protected and what is not |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Updating, moving, and what a server would need |
| [MULTI_USER.md](docs/MULTI_USER.md) | The plan for more than one user |
| [EMAIL.md](docs/EMAIL.md) | Reading emails, and how Gmail could be added |

## Limits

- The rules read wording, not intent. Read the advert before you apply, and before you give up on it.
- "Not found" on the register can mean the employer is listed under its legal name. "Licensed" does not mean this particular role will be sponsored.
- A recruiter's own licence says nothing about the employer it is hiring for, so recruiters are flagged. The check is based on the company name, so it will miss some.
- With scoring on, your `profile.md` and the advert text are sent to Anthropic. Without a key, nothing about you leaves your computer.
- AI scores and drafts are suggestions. Check every claim in a draft before you send it.

## How this was built

I started this to find graduate jobs that sponsor visas. I tested it, found problems and decided what to change. Much of the code was written with Claude Code.
