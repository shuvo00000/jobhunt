# Development log

## 2026-12-25: After the first release

- The README has a banner and pictures. The person, the companies and the jobs in them are invented.
- Taking the pictures showed an AI review that said "Your experience with Docker and AWS" about a profile with only Docker. Every skill in such a sentence now counts as a claim about the person, unless it stands in the part about the employer's need. A sentence that claims too much is replaced by a plain one.
- Emails from test companies, such as "invites you to an assessment", are recognised.

## 2026-12-25: Phase 6

**Done**

- Security review, with the results in [SECURITY.md](SECURITY.md). Security headers, a limit on request size, and refusal of cross-site requests even without an `Origin`.
- An error log that Settings shows, for the server and the interface. Keys and email addresses are removed.
- Daily and manual backups as one file, and `backend.restore` to put one back.
- A setup guide that ticks itself off, with 16 companies whose boards were checked and need no key.
- `setup.cmd`, tested on a fresh copy.
- Every page is checked for accessibility problems in both themes.
- Pages load when they are opened. Adverts on the Applications page are read ahead too.
- [DEPLOYMENT.md](DEPLOYMENT.md) and [MULTI_USER.md](MULTI_USER.md). One constant, `OWNER`, now decides whose profile is used.

**Decisions**

- *No half-finished login.* The plan is written down, and the code has one place to change.
- *Errors stay on the computer.* An error service would receive personal data.
- *Restoring is a command, not a button.* Replacing the database under a running server is how data gets lost.

**Found by the review**

- Three readers became very slow on crafted text. One took minutes on a CV made of a single long word.
- The README promised Python 3.10, and three lines needed 3.12. `ruff.toml` now checks this.
- The installer failed on a fresh copy, because `npmw.cmd` left the caller in another folder.
- Four accessibility problems, among them charts that took the keyboard focus while hidden from screen readers.

**Tests on GitHub** pass on Windows and Linux, with Python 3.10 and 3.13. The installer, the interface and the end-to-end tests run on Windows only.

**Measured** with 3,100 jobs and 500 applications: every page answers in under 0.4 seconds once adverts are read, which happens in the background after the start.

**Known limits**

- macOS has not been tried.
- Adzuna, Reed and Anthropic have never been used with real keys here.

## 2026-12-25: Phase 5

**Done**

- The assistant. Rules recognise common requests at once. A model picks a tool or answers in words only when they do not. Migration `0005`.
- Interview practice: 46 technical questions with the points a good answer covers, stories by their four parts, questions about your own projects, and a guide for each job.
- Outcome analysis, weekly priorities and an Analytics page.
- Two more agents, for interviews and strategy, and a weekly review that can be scheduled.
- Reading a pasted email. The Gmail design is in [EMAIL.md](EMAIL.md), and nothing connects to Gmail.
- An error on one page no longer empties the whole window.

**Decisions**

- *The assistant offers and you confirm.* Its replies are built from results, so it cannot say that it did something it did not do. Sentences in which a model claims an action are removed.
- *Rules give the score for an answer, and the model only comments.* The score counts points that were mentioned. It cannot tell whether they were explained correctly, and the page says so.
- *Groups with fewer than five applications are not compared.*
- *Outlines for stories use the profile* and say what is missing, instead of filling it in.

**Found by testing**

- Leaving the assistant emptied the window in current Edge, because `scrollIntoView` now returns a promise and React called it as a clean-up.
- The model chose a tool for "How should I answer when they ask about salary?". Questions for advice now go straight to an answer.
- One weak practice answer was reported as a pattern. It now takes three.

**Known limits**

- Requests are recognised in English, and by their wording.
- General advice from the 8B model is plain and sometimes weak. It is marked as written by a model.
- The points in an answer are found by words, so an unusual but good answer can score low.

**Next: Phase 6**

- Onboarding, error monitoring, performance and security review, deployment preparation, and readiness for more than one user.

## 2026-12-25: Phase 4

**Done**

- Five agents with typed input and output, and a toolbox that refuses any tool that is not on the agent's list.
- An orchestrator that keeps the state of each run in the database: retries, optional steps, stopping, trying again, and going on after a restart. Migration `0004`.
- Questions that wait for a person: shortlist, plan a follow-up, or go on although something speaks against a job.
- Schedules (APScheduler), a pause for everything, run history with logs, and the Automation Centre.
- "Prepare both in the background" on each job.

**Decisions**

- *One worker, one run at a time.* A local model uses the whole computer, and SQLite allows one writer.
- *Agents propose, `Orchestrator.decide` acts.* It is the only place where an agent's idea changes an application.
- *A "no" is remembered.* A job is suggested once. A refused follow-up is not suggested again for 14 days.
- *A missed schedule runs once*, not once for every missed time. After a pause, missed times are dropped.
- *Retrying starts at the first step that had a problem* and repeats what built on it.

**Found by testing**

- The worker kept a change open while a tool ran, which locked the database for the browser during AI reviews. It now commits before every tool.
- A live run was killed in the middle of an AI review. After the restart it went on with that step and repeated nothing else.
- The model repeated its own sentences in a letter. Repeats are now dropped.

**Known limits**

- Schedules need JobHunt to be running. There are no notifications outside the browser.
- Stopping takes effect before the next tool call, so an AI answer that has started is finished first.
- Start only one copy of JobHunt on a database. It checks its own port, not others.

## 2026-12-25: Ollama and Phase 3

**Done**

- Ollama set up and tested with real models. Reviews redesigned because of it (below).
- Uploads (PDF and Word) checked by content and size, stored under random names, and never changed. Migration `0003`.
- A CV is read into suggestions for the profile. Nothing is saved until the form is.
- CVs and cover letters for one job, from the profile only, with or without a model. Editing, warnings, approval, then Word or PDF.
- Files can be attached to an application, and appear in its timeline.

**What real models taught us** (llama3.2 3B and llama3.1 8B, on real adverts)

| Seen | Changed |
| --- | --- |
| Asked to copy quotes, 3B left them empty, so nearly every strength was thrown away | The model gets numbered points and answers with the numbers |
| Both judged badly: "you don't mention Java, Rust, Scala or C" when any one language would do | Rules judge, the model explains |
| "In my final-year project", which the profile never said | Such phrases must be in the profile |
| "A solid understanding of query optimisers", taken from the advert | A sentence about you may not use the advert's words |
| "Enjoys backend services" became "experience in backend services" | A reworded CV line may add only joining words and plain verbs |
| 8B once wrote without stopping | Length limits in the format, a cap on the answer, one retry |
| 8B read a CV worse than the rules did | CVs are read by rules only |

**Known limits**

- The checks compare words. They cannot tell whether a sentence is true, and they refuse some that are.
- CV layouts with columns or text in pictures are read less well. Two layouts are tested.
- Reviews and letters take about a minute on this laptop.

## 2026-12-25: Phase 2

**Done**

- Full profile: projects, education, work experience, certifications, achievements and contact details (migration `0002`, additions only).
- `requirements.py` reads an advert by section, and sorts skills into asked for, nice to have and only mentioned. "Java, Python or similar" is one requirement that any of them meets.
- Every skill is judged as have, related (half credit) or missing, with where the profile shows it.
- New score parts: projects and work, education, and overall wording (TF-IDF, given as a rank among all adverts found).
- Skill Gaps page, counted from jobs that score at least 50, or that you saved or track.
- AI layer with Ollama and Anthropic behind one interface, and a stored review of a job.
- Right to work wording is shown separately from the sponsorship label.

**Decisions**

- *AI does not touch the score.* The score stays free, instant, repeatable and explainable.
- *A model's claims are checked.* Quotes that are not in the advert or the profile are thrown away with their point.
- *An API key alone does not switch the browser to a paid service.* `AI_PROVIDER` must say so.
- *Contact details, name and work authorisation are never put in a prompt.*
- *The rank among other adverts replaces a raw similarity number*, which has no meaning by itself.

**Found by using real adverts**

- Many technology names are in a paragraph about the company, not in the requirements. Counting them as required marked everyone down.
- A hardware role came first for a software graduate in Phase 1. Graduate software roles now lead.
- Skills taught on a degree were reported as missing. Studies and certifications now count as evidence.

**Known limits**

- Reviews were tested with a stand-in server that answers like Ollama, not with a real model. Small models may give short reviews or have many points removed.
- The rules were shaped on 100 adverts from three employers. Other layouts will be read less well.
- The lowest salary is stored but not scored yet, because most adverts give no salary.

## 2026-12-25: Phases 0 and 1

**Done**

- Assessment of the existing project ([ASSESSMENT.md](ASSESSMENT.md)).
- FastAPI backend over the existing engine, sharing `jobs.db` with the command line.
- React interface: overview, discover, recommended, saved, applications, match profile, settings.
- Rule-based suitability. This is an early slice of Phase 2, because ranking jobs is part of the basic use.

**Decisions**

- *The stage lives only in `jobs.status`.* A second copy in `applications` would drift when the command line changes it.
- *Unfinished pages are not in the menu.* AI Assistant, Documents, Interview Preparation, Analytics and Automation will appear when they work.
- *A score needs at least half of the scoring weight to be judged.* Otherwise the page says there is too little information.
- *Dates are local time stored as text*, because the existing tables already do that.
- *The scheduler is not installed yet.* It belongs to Phase 4.

**Found by using real adverts**

- An advert that names one or two skills scored a perfect skills match. Now counted out of at least four.
- Company boards have no salary field, but the range is often in the text. It is now read from there, and labelled.
- "Open to part time" was read as a part-time job.
- Clicking Save while a tag was half typed did nothing, because the page moved under the pointer.

**Known limits**

- Adzuna and Reed have only been tested with simulated replies, because no keys were available.
- A closed advert is not detected. The job page shows when it was last seen on the board.
- Skills come from a fixed list plus your own.
- There is no login, so the server only listens on this computer.
- `jobhunt_core/storage.py` uses `sqlite3` directly, so PostgreSQL needs that module ported.
