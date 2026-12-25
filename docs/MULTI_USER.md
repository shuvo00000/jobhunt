# More than one user

JobHunt has one user today, and there is no half-finished account system in the code. This page is the plan for adding one.

## Why it is ready for that

- **One place decides whose profile it is.** `OWNER` in `backend/models.py` is the only owner, and `get_profile` in `backend/deps.py` is the only way in which requests get it. A login would replace the constant with the signed-in user there.
- **Services take the profile as an argument.** Matching, writing, interviews and strategy work with the `Matcher` they are given, and never look a user up.
- **Agents get their context from the run.** A run would carry its owner, and `Context` would pass it on.
- **Stored AI answers cannot mix.** Their key contains the profile, so two people never see each other's review.

## What would change in the database

| Table | Change |
| --- | --- |
| `users` (new) | Email, password hash, created |
| `candidate_profile` | `user_id`, unique |
| `education`, `employment`, `projects` | Nothing, they belong to a profile |
| `jobs` | Keep the advert only. Adverts are public and can be shared |
| `user_jobs` (new) | `user_id`, `job_uid`, and what is personal in `jobs` today: `status`, `saved_at`, `notes`, `verdict`, `score`, `pitch` |
| `history`, `applications`, `follow_ups`, `activity` | Point to `user_jobs` |
| `documents`, `job_searches`, `discovery_runs`, `agent_runs`, `approvals`, `automation_schedules`, `interview_sessions`, `conversations`, `user_settings` | `user_id`, with an index |

The largest step is splitting `jobs`. The command line reads its stages from that table, so `jobhunt_core/storage.py` changes at the same time.

## Order of work

1. Add `users` and `user_id`, with your present data belonging to the first user. Nothing changes for you.
2. Split `jobs` into `jobs` and `user_jobs`.
3. Add sign-in with sessions in a cookie (`HttpOnly`, `Secure`, `SameSite=Strict`), and replace `OWNER`.
4. Add a test that signs in as two people and asks for every address with the other person's ids. Each must answer 404.
5. Only then make it reachable from outside.
