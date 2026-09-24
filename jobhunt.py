#!/usr/bin/env python3
"""A small, dependency-free job-search assistant for UK graduate roles.

It fetches jobs from configured sources, removes obvious mismatches, stores the
results in SQLite, optionally scores them with Anthropic, and writes a daily
Markdown digest.  It never submits applications or sends mail unless you pass
the relevant command-line option.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import smtplib
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "jobs.db"
DIGEST_DIR = ROOT / "digests"
LETTER_DIR = ROOT / "cover_letters"
PROFILE_PATH = ROOT / "profile.md"
VALID_STATUSES = {"new", "applied", "interview", "rejected", "offer", "archived", "filtered"}

DEFAULT_SEARCH_TERMS = [
    "graduate software engineer", "junior software engineer",
    "junior python developer", "graduate developer", "android developer graduate",
]
DEFAULT_TITLE_EXCLUSIONS = [
    "senior", "lead", "principal", "staff", "head of", "manager", "architect",
    "director", "contract", "sales", "recruiter",
]
DEFAULT_BODY_EXCLUSIONS = [
    "security clearance", "sc cleared", "dv cleared", "must be sc", "security cleared",
    "no sponsorship", "unable to sponsor", "cannot provide sponsorship",
    "5+ years", "6+ years", "7+ years", "8+ years", "10+ years",
]


def load_env() -> None:
    """Read a local .env without overwriting actual environment variables."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env_list(name: str, default: list[str]) -> list[str]:
    value = os.environ.get(name, "")
    return [item.strip() for item in value.split(",") if item.strip()] if value else default


def config() -> dict[str, Any]:
    return {
        "terms": env_list("SEARCH_TERMS", DEFAULT_SEARCH_TERMS),
        "location": os.environ.get("LOCATION", "London"),
        "distance": int(os.environ.get("DISTANCE_MILES", "25")),
        "max_days": int(os.environ.get("MAX_DAYS_OLD", "3")),
        "title_exclusions": [s.lower() for s in env_list("TITLE_MUST_NOT_CONTAIN", DEFAULT_TITLE_EXCLUSIONS)],
        "body_exclusions": [s.lower() for s in env_list("BODY_MUST_NOT_CONTAIN", DEFAULT_BODY_EXCLUSIONS)],
        "greenhouse_boards": env_list("GREENHOUSE_BOARDS", []),
        "lever_sites": env_list("LEVER_SITES", []),
    }


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            uid TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL,
            company TEXT, location TEXT, url TEXT, posted TEXT, description TEXT,
            score INTEGER, verdict TEXT, pitch TEXT, status TEXT NOT NULL DEFAULT 'new',
            first_seen TEXT NOT NULL, updated_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS jobs_status_idx ON jobs(status)")
    conn.commit()
    return conn


def get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(url, headers=headers or {"User-Agent": "jobhunt/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> Any:
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_or_warn(label: str, url: str, headers: dict[str, str] | None = None) -> Any | None:
    try:
        return get_json(url, headers)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        print(f"  {label}: {error}", file=sys.stderr)
        return None


def strip_html(value: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value or "")).strip()


def fetch_adzuna(term: str, settings: dict[str, Any]) -> list[dict[str, Any]]:
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        return []
    params = urllib.parse.urlencode({
        "app_id": app_id, "app_key": app_key, "results_per_page": 50, "what": term,
        "where": settings["location"], "distance": int(settings["distance"] * 1.60934),
        "max_days_old": settings["max_days"], "content-type": "application/json",
    })
    data = fetch_or_warn("Adzuna", f"https://api.adzuna.com/v1/api/jobs/gb/search/1?{params}") or {}
    return [{
        "uid": f"adzuna:{row.get('id')}", "source": "adzuna", "title": (row.get("title") or "").strip(),
        "company": ((row.get("company") or {}).get("display_name") or "").strip(),
        "location": ((row.get("location") or {}).get("display_name") or "").strip(),
        "url": row.get("redirect_url") or "", "posted": (row.get("created") or "")[:10],
        "description": strip_html(row.get("description")),
    } for row in data.get("results", [])]


def fetch_reed(term: str, settings: dict[str, Any]) -> list[dict[str, Any]]:
    key = os.environ.get("REED_API_KEY")
    if not key:
        return []
    params = urllib.parse.urlencode({
        "keywords": term, "locationName": settings["location"],
        "distanceFromLocation": settings["distance"], "resultsToTake": 50,
    })
    token = base64.b64encode(f"{key}:".encode()).decode()
    data = fetch_or_warn("Reed", f"https://www.reed.co.uk/api/1.0/search?{params}", {"Authorization": f"Basic {token}"}) or {}
    return [{
        "uid": f"reed:{row.get('jobId')}", "source": "reed", "title": (row.get("jobTitle") or "").strip(),
        "company": (row.get("employerName") or "").strip(), "location": (row.get("locationName") or "").strip(),
        "url": row.get("jobUrl", ""), "posted": row.get("date", ""),
        "description": strip_html(row.get("jobDescription")),
    } for row in data.get("results", [])]


def fetch_greenhouse(board: str) -> list[dict[str, Any]]:
    data = fetch_or_warn(f"Greenhouse/{board}", f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(board)}/jobs?content=true") or {}
    return [{
        "uid": f"greenhouse:{board}:{row.get('id')}", "source": "greenhouse", "title": (row.get("title") or "").strip(),
        "company": board, "location": ((row.get("location") or {}).get("name") or ""),
        "url": row.get("absolute_url") or "", "posted": (row.get("updated_at") or "")[:10],
        "description": strip_html(row.get("content")),
    } for row in data.get("jobs", [])]


def fetch_lever(site: str) -> list[dict[str, Any]]:
    rows = fetch_or_warn(f"Lever/{site}", f"https://api.lever.co/v0/postings/{urllib.parse.quote(site)}?mode=json") or []
    return [{
        "uid": f"lever:{site}:{row.get('id')}", "source": "lever", "title": row.get("text", "").strip(),
        "company": site, "location": (row.get("categories") or {}).get("location", ""),
        "url": row.get("hostedUrl", ""), "posted": "",
        "description": strip_html(row.get("descriptionPlain") or row.get("description")),
    } for row in rows]


def fetch_demo() -> list[dict[str, Any]]:
    return json.loads((ROOT / "sample_jobs.json").read_text(encoding="utf-8"))


def fetch_all(settings: dict[str, Any], demo: bool) -> list[dict[str, Any]]:
    if demo:
        return fetch_demo()
    jobs: list[dict[str, Any]] = []
    for term in settings["terms"]:
        print(f"searching: {term}")
        jobs.extend(fetch_adzuna(term, settings))
        jobs.extend(fetch_reed(term, settings))
    for board in settings["greenhouse_boards"]:
        jobs.extend(fetch_greenhouse(board))
    for site in settings["lever_sites"]:
        jobs.extend(fetch_lever(site))
    return jobs


def passes_rules(job: dict[str, Any], settings: dict[str, Any]) -> tuple[bool, str]:
    title, body = job["title"].lower(), job["description"].lower()
    for phrase in settings["title_exclusions"]:
        if phrase in title:
            return False, f"title contains '{phrase}'"
    for phrase in settings["body_exclusions"]:
        if phrase in body:
            return False, f"description contains '{phrase}'"
    return True, ""


def score_job(job: dict[str, Any], profile: str) -> dict[str, Any] | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    prompt = f'''Screen this job advert for the candidate below. Score fit from 1 to 10. Penalise a role that requires commercial experience the candidate lacks. Return only JSON with integer score, verdict (max 25 words), and pitch (one cover-letter opening sentence).

CANDIDATE PROFILE:\n{profile}\n\nJOB:\nTitle: {job['title']}\nCompany: {job['company']}\nLocation: {job['location']}\nDescription: {job['description'][:4000]}'''
    try:
        data = post_json("https://api.anthropic.com/v1/messages", {
            "model": os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001"), "max_tokens": 400,
            "messages": [{"role": "user", "content": prompt}],
        }, {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
        text = "".join(item.get("text", "") for item in data.get("content", [])).replace("```json", "").replace("```", "").strip()
        result = json.loads(text)
        score = int(result["score"])
        if not 1 <= score <= 10:
            raise ValueError("score was outside 1-10")
        return {"score": score, "verdict": str(result.get("verdict", "")), "pitch": str(result.get("pitch", ""))}
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, ValueError) as error:
        print(f"  scoring {job['title']}: {error}", file=sys.stderr)
        return None


def save_job(conn: sqlite3.Connection, job: dict[str, Any]) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute("""
        INSERT INTO jobs (uid, source, title, company, location, url, posted, description, score, verdict, pitch, status, first_seen, updated_at)
        VALUES (:uid, :source, :title, :company, :location, :url, :posted, :description, :score, :verdict, :pitch, :status, :first_seen, :updated_at)
        ON CONFLICT(uid) DO UPDATE SET source=excluded.source, title=excluded.title, company=excluded.company,
          location=excluded.location, url=excluded.url, posted=excluded.posted, description=excluded.description,
          score=COALESCE(excluded.score, jobs.score), verdict=COALESCE(excluded.verdict, jobs.verdict),
          pitch=COALESCE(excluded.pitch, jobs.pitch), updated_at=excluded.updated_at
    """, {**job, "score": job.get("score"), "verdict": job.get("verdict"), "pitch": job.get("pitch"),
           "status": job.get("status", "new"), "first_seen": job.get("first_seen", now), "updated_at": now})
    conn.commit()


def unseen_jobs(conn: sqlite3.Connection, jobs: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    fresh, seen = [], set()
    for job in jobs:
        if not job.get("uid") or not job.get("title") or job["uid"] in seen:
            continue
        seen.add(job["uid"])
        if conn.execute("SELECT 1 FROM jobs WHERE uid = ?", (job["uid"],)).fetchone() is None:
            fresh.append(job)
    return fresh


def write_digest(jobs: list[dict[str, Any]]) -> Path:
    DIGEST_DIR.mkdir(exist_ok=True)
    path = DIGEST_DIR / f"{datetime.now():%Y-%m-%d}.md"
    ranked = sorted(jobs, key=lambda item: item.get("score") or 0, reverse=True)
    lines = [f"# Job digest, {datetime.now():%d %B %Y}", "", f"{len(ranked)} new roles passed the filters.", ""]
    for job in ranked:
        badge = f"**{job['score']}/10**" if job.get("score") else "unscored"
        lines += [f"## {job['title']} at {job['company']} ({badge})", f"{job['location']} | posted {job['posted']} | {job['source']}"]
        if job.get("verdict"):
            lines.append(f"> {job['verdict']}")
        if job.get("pitch"):
            lines.append(f"Suggested opening: {job['pitch']}")
        lines += [f"[Open application]({job['url']})", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def find_job(conn: sqlite3.Connection, uid: str) -> sqlite3.Row | None:
    exact = conn.execute("SELECT * FROM jobs WHERE uid = ?", (uid,)).fetchone()
    if exact:
        return exact
    matches = conn.execute("SELECT * FROM jobs WHERE uid LIKE ?", (f"%{uid}%",)).fetchall()
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError(f"'{uid}' matches multiple jobs; use the full UID")
    return None


def set_status(conn: sqlite3.Connection, uid: str, status: str) -> None:
    if status not in VALID_STATUSES:
        raise ValueError(f"status must be one of: {', '.join(sorted(VALID_STATUSES))}")
    job = find_job(conn, uid)
    if not job:
        raise ValueError(f"job not found: {uid}")
    conn.execute("UPDATE jobs SET status = ?, updated_at = ? WHERE uid = ?", (status, datetime.now().isoformat(timespec="seconds"), job["uid"]))
    conn.commit()
    print(f"{job['title']} at {job['company']}: {status}")


def report(conn: sqlite3.Connection) -> None:
    counts = {row["status"]: row["total"] for row in conn.execute("SELECT status, COUNT(*) AS total FROM jobs GROUP BY status")}
    print("Application report")
    for status in ("new", "applied", "interview", "offer", "rejected", "archived", "filtered"):
        print(f"  {status:10} {counts.get(status, 0)}")


def draft_cover_letter(conn: sqlite3.Connection, uid: str, profile: str) -> Path:
    job = find_job(conn, uid)
    if not job:
        raise ValueError(f"job not found: {uid}")
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY is required to draft a cover letter")
    prompt = f"""Draft a concise, truthful cover letter for this candidate and job. Do not invent experience. Use a professional UK tone. Return plain text only.\n\nCANDIDATE:\n{profile}\n\nJOB:\n{job['title']} at {job['company']}\n{job['description'][:6000]}"""
    try:
        data = post_json("https://api.anthropic.com/v1/messages", {"model": os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001"), "max_tokens": 900, "messages": [{"role": "user", "content": prompt}]}, {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
        letter = "".join(item.get("text", "") for item in data.get("content", [])).strip()
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"cover-letter request failed: {error}") from error
    LETTER_DIR.mkdir(exist_ok=True)
    safe_name = re.sub(r"[^a-z0-9]+", "-", f"{job['company']}-{job['title']}".lower()).strip("-")[:70]
    path = LETTER_DIR / f"{datetime.now():%Y-%m-%d}-{safe_name}.md"
    path.write_text(f"# {job['title']}, {job['company']}\n\n{letter}\n", encoding="utf-8")
    return path


def send_digest(path: Path) -> None:
    required = ["SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_TO"]
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ValueError(f"email requested but missing: {', '.join(missing)}")
    message = EmailMessage()
    message["Subject"] = f"Job digest, {datetime.now():%d %B %Y}"
    message["From"], message["To"] = os.environ["SMTP_FROM"], os.environ["SMTP_TO"]
    message.set_content(path.read_text(encoding="utf-8"))
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=30) as server:
        server.starttls()
        server.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
        server.send_message(message)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="run against bundled sample adverts")
    parser.add_argument("--no-llm", action="store_true", help="skip AI scoring")
    parser.add_argument("--limit", type=int, default=20, help="maximum new jobs to score")
    parser.add_argument("--email", action="store_true", help="email this run's digest using configured SMTP")
    parser.add_argument("--applied", metavar="UID", help="mark an existing job as applied")
    parser.add_argument("--set-status", nargs=2, metavar=("UID", "STATUS"), help="set a tracked job status")
    parser.add_argument("--report", action="store_true", help="print status counts and exit")
    parser.add_argument("--draft", metavar="UID", help="write an AI cover-letter draft for a tracked job")
    return parser.parse_args()


def main() -> int:
    load_env()
    args, conn = parse_args(), init_db()
    try:
        if args.applied:
            set_status(conn, args.applied, "applied")
            return 0
        if args.set_status:
            set_status(conn, args.set_status[0], args.set_status[1])
            return 0
        if args.report:
            report(conn)
            return 0
        profile = PROFILE_PATH.read_text(encoding="utf-8") if PROFILE_PATH.exists() else "(No profile.md found.)"
        if args.draft:
            print(f"Wrote {draft_cover_letter(conn, args.draft, profile)}")
            return 0
        settings = config()
        raw = fetch_all(settings, args.demo)
        fresh = unseen_jobs(conn, raw)
        print(f"{len(raw)} fetched; {len(fresh)} new")
        kept: list[dict[str, Any]] = []
        for job in fresh:
            ok, reason = passes_rules(job, settings)
            if ok:
                kept.append(job)
            else:
                job.update(status="filtered", verdict=reason)
                save_job(conn, job)
        print(f"{len(kept)} passed filters; {len(fresh) - len(kept)} filtered")
        if not args.no_llm:
            for job in kept[:args.limit]:
                result = score_job(job, profile)
                if result:
                    job.update(result)
        for job in kept:
            save_job(conn, job)
        digest = write_digest(kept)
        print(f"Wrote {digest}")
        if args.email and kept:
            send_digest(digest)
            print(f"Emailed digest to {os.environ['SMTP_TO']}")
        elif args.email:
            print("Nothing new today, digest not emailed")
        return 0
    except (ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
