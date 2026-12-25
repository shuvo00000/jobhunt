# Technical assessment (Phase 0)

Written on 2026-12-25, before any web application code.

## What exists

A command line tool, standard library only. 44 tests pass. The sponsorship rules score 109 of 114 on the labelled cases.

| Module | Does | Decision |
| --- | --- | --- |
| `sources.py`, `net.py`, `text.py` | Adzuna, Reed, Greenhouse, Lever, with retries and clean text | Reuse. One small addition: choose sources per search |
| `rules.py` | Sponsorship wording, experience limits, hiding with reasons | Reuse as is |
| `register.py` | Home Office register lookup | Reuse as is |
| `storage.py` | SQLite `jobs` and `history`, deduplication | Reuse. Add four statuses for the web pipeline |
| `jobhunt.py` `sort_jobs` | Label, filter, fetch full text, save | Reuse from the web discovery service |
| `ai.py` | Anthropic scoring and letters | Keep for the command line. Put behind a provider interface in Phase 2 |
| `digest.py` | Markdown digest and email | Keep for the command line |

## Gaps and debt

- There is no interface other than the terminal, and searches can only be set in `.env`.
- Known adverts are never updated: a changed salary or closing date is ignored.
- Salary, work mode and level are only text, so they cannot be filtered.
- `history` has no primary key, and timestamps are local time stored as text.
- Suitability needs a paid API key. There is no free fallback.
- All of version 2 is uncommitted on the `improvements` branch. **Commit it before anything else.**

## Architecture

```
jobhunt.py, jobhunt_core/   existing engine and command line (kept)
backend/                    FastAPI application
  routes/                   HTTP only: validation and status codes
  services/                 discovery, applications, matching, dashboard
  models.py, migrations/    SQLAlchemy models and Alembic migrations
  tests/
frontend/                   React, TypeScript, Vite, Tailwind
```

The backend imports the engine. The engine never imports the backend, so the command line still runs with no packages installed.

## Database plan

One database, `jobs.db`, shared by the command line and the web application.

1. The existing `jobs` and `history` tables stay the source of truth for adverts and stages. A stage set in the browser shows in `--report`, and the other way round.
2. The web application adds nullable columns to `jobs`, and new tables. Nothing is dropped or rewritten.
3. Before a migration touches an existing database, a copy is saved in `data/backups/`.

The models work on PostgreSQL. `storage.py` does not, because it uses `sqlite3` directly. Moving to PostgreSQL means porting that one module.
