# How it works, following one advert

Read this with the code open. Each step names the function to look at.

## 1. Fetching: `sources.fetch_all`

Each job board replies in its own format. `make_job` turns them all into the same dictionary, so nothing after this step needs to know which board a job came from.

Each source runs inside a `try`. If Reed is down, the others still run and the digest says what failed. If every source fails, the program stops with an error, because an empty digest would look like "no jobs today".

**Details worth knowing**

- Greenhouse sends HTML that is escaped (`&lt;p&gt;`). `text.strip_html` has to unescape it first, or the tags stay in the text.
- Greenhouse's `updated_at` changes whenever someone edits the advert. `first_published` is the real date.
- Lever keeps the requirements in a separate field called `lists`. Reading only the description misses them.

## 2. Skipping what you have seen: `storage.only_new`

A job is skipped if its UID is already in the database. It is also skipped if a **different** board already gave us the same company and title. Two jobs on the **same** board are never merged, because one agency can post ten separate "Software Engineer" roles.

The boards with full adverts go first, so the better copy is the one kept.

## 3. Reading the sponsorship wording: `rules.read_sponsorship`

The advert is split into sentences and each one is checked for a refusal first, then an offer. The order matters: "we do not offer sponsorship" contains the words "offer sponsorship".

`GAP` is the piece to understand. It lets a few words sit between "cannot" and "sponsor", but stops at a comma or at words such as "we" and "if". Without it, "Don't worry, we sponsor visas" would read as a refusal.

| Result | When | What happens |
| --- | --- | --- |
| refuses | A clear refusal, or citizens only | Hidden |
| doubtful | It says both, or asks for unrestricted right to work | Shown last, with the sentence |
| offers | A clear offer | Shown first |
| unclear | Not mentioned, which is most adverts | Shown, and the register decides where |

## 4. Deciding what to hide: `rules.reason_to_hide`

Showing a bad job costs a minute. Hiding a good one costs the job, and you never find out. So a job is hidden only on clear evidence, and every hidden job is listed with its reason.

Words are matched whole. Version 1 checked `"sales" in title`, which hid every Salesforce job.

## 5. Checking the employer: `register.Register`

The Home Office file is about 10 MB. Searching every row for every job would be slow, so `Register` builds two dictionaries once: one from tidy name to official name, and one from first word to all names starting with it. After that, an exact lookup takes the same time however long the file is.

`tidy` turns "MONZO BANK LTD." and "Monzo Bank Limited" into the same text. A partial match, such as "Monzo", is reported as "similar" and never as "licensed".

## 6. Saving: `storage`

There are two tables. `jobs` holds one row per advert. `history` holds one row per status change. History is what makes the interview rate correct: a job rejected after an interview still counts as having reached interview, even though its current status is "rejected".

The most interesting query is `to_follow_up`. It joins the two tables to find applications with no news for 14 days.

## 7. Scoring: `ai.score`

The reply has to match a JSON schema. The code still checks the result, because the schema cannot force the score to be between 1 and 10.

The advert is text from the internet, so the prompt tells the model not to follow instructions inside it. Scores are saved one at a time, so a crash loses nothing, and jobs over the limit are picked up by the next run.

## 8. The digest: `digest.write`

The file is rebuilt from everything first seen today. Version 1 wrote only the current run's jobs, so a second run on the same day replaced the morning's list with an empty one.

---

## Questions to be ready for

Answer these out loud, in your own words, with the code closed. If one is hard, that is the part to read again.

1. Why is "unclear" a separate result, and not treated as a pass?
2. Which mistake is worse here, showing a bad job or hiding a good one? Where does the code show that choice?
3. Why use rules for sponsorship and a language model for fit? What would change if you swapped them?
4. Why does the README report 26 of 34 when the current score is 109 of 114?
5. What would break first if this had a thousand users?
6. How does `only_new` decide that two adverts are the same job? When would it be wrong?
7. Why does an error message never include the web address?

## Good next steps to build yourself

- Paste wording from ten real adverts into `evals/sponsorship_cases.json`, label them, and run the evaluation. Fix one miss.
- Write a SQL query that shows which weekday most jobs are first seen, then add it to `--report`.
- Put `--list` and `--show` behind two FastAPI endpoints.
