"""The SQLite database: what has been seen, and what happened to each application."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta

from .register import tidy

STATUSES = ("new", "shortlisted", "preparing", "applied", "assessment", "interview", "offer", "rejected", "withdrawn",
            "archived", "filtered")

# Columns added since version 1. An existing jobs.db is upgraded in place.
NEW_COLUMNS = {
    "salary": "TEXT", "closes": "TEXT", "full_text": "INTEGER", "same_job": "TEXT",
    "sponsorship": "TEXT", "sponsorship_note": "TEXT", "licence": "TEXT", "licence_name": "TEXT", "notes": "TEXT",
}
SAVED = ["uid", "source", "title", "company", "location", "url", "posted", "description", "verdict", "status",
         "salary", "closes", "full_text", "same_job", "sponsorship", "sponsorship_note", "licence", "licence_name"]


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect(path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                uid TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL,
                company TEXT, location TEXT, url TEXT, posted TEXT, description TEXT,
                score INTEGER, verdict TEXT, pitch TEXT, status TEXT NOT NULL DEFAULT 'new',
                first_seen TEXT NOT NULL, updated_at TEXT NOT NULL
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history (
                uid TEXT NOT NULL REFERENCES jobs(uid), status TEXT NOT NULL, at TEXT NOT NULL
            )""")
        _upgrade(conn)
        conn.execute("CREATE INDEX IF NOT EXISTS jobs_status_idx ON jobs(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS jobs_same_idx ON jobs(same_job)")
    return conn


def _upgrade(conn: sqlite3.Connection) -> None:
    present = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    for name, kind in NEW_COLUMNS.items():
        if name not in present:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {kind}")
    if "same_job" not in present:
        for row in conn.execute("SELECT uid, title, company FROM jobs").fetchall():
            conn.execute("UPDATE jobs SET same_job = ? WHERE uid = ?", (same_job_key(row), row["uid"]))
        # Version 1 kept no history, so the last change is the best date we have.
        conn.execute("""INSERT INTO history SELECT uid, status, updated_at FROM jobs
                        WHERE status NOT IN ('new', 'filtered')""")


def same_job_key(job) -> str:
    """The same role on two boards gets the same key."""
    company, title = tidy(job["company"] or ""), re.sub(r"[^a-z0-9+#]+", " ", (job["title"] or "").lower()).strip()
    return f"{company}|{title}" if company and title else ""


def only_new(conn: sqlite3.Connection, jobs: list) -> tuple:
    """Return (unseen jobs, how many were the same role from a second board).

    Only different boards are compared. One agency can post many separate
    "Software Engineer" jobs on the same board, and those are not duplicates.
    """
    # Go through the boards with the fullest text first, so that copy is the one kept.
    order = {"greenhouse": 0, "lever": 1, "reed": 2, "adzuna": 3}
    fresh, seen, boards, repeats = [], set(), {}, 0
    for job in sorted(jobs, key=lambda item: order.get(item["source"], 9)):
        if not job["title"] or job["uid"] in seen:
            continue
        seen.add(job["uid"])
        if conn.execute("SELECT 1 FROM jobs WHERE uid = ?", (job["uid"],)).fetchone():
            continue
        key = job["same_job"] = same_job_key(job)
        if key:
            earlier = conn.execute("SELECT 1 FROM jobs WHERE same_job = ? AND source <> ? AND first_seen > ?",
                                   (key, job["source"], days_ago(60))).fetchone()
            if earlier or boards.setdefault(key, job["source"]) != job["source"]:
                repeats += 1
                continue
        fresh.append(job)
    return fresh, repeats


def days_ago(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")


def save(conn: sqlite3.Connection, job: dict) -> None:
    row = {name: job.get(name) for name in SAVED}
    row.update(status=job.get("status") or "new", first_seen=now(), updated_at=now())
    names = ", ".join(row)
    with conn:
        conn.execute(f"INSERT OR IGNORE INTO jobs ({names}) VALUES ({', '.join(':' + name for name in row)})", row)


def save_score(conn: sqlite3.Connection, uid: str, result: dict) -> None:
    with conn:
        conn.execute("UPDATE jobs SET score = ?, verdict = ?, pitch = ?, updated_at = ? WHERE uid = ?",
                     (result["score"], result["verdict"], result["pitch"], now(), uid))


def waiting_for_score(conn: sqlite3.Connection, limit: int) -> list:
    """Unscored jobs from the last fortnight, including any an earlier run did not get to."""
    return conn.execute("""SELECT * FROM jobs WHERE status = 'new' AND score IS NULL AND source <> 'demo'
                           AND first_seen > ? ORDER BY first_seen DESC LIMIT ?""", (days_ago(14), limit)).fetchall()


def find(conn: sqlite3.Connection, text: str) -> sqlite3.Row:
    """Find one job by its full UID or any part of it that is unique."""
    exact = conn.execute("SELECT * FROM jobs WHERE uid = ?", (text,)).fetchone()
    if exact:
        return exact
    matches = conn.execute("SELECT * FROM jobs WHERE instr(uid, ?) > 0", (text,)).fetchall()
    if len(matches) > 1:
        raise ValueError(f"'{text}' matches {len(matches)} jobs, so use the full UID")
    if not matches:
        raise ValueError(f"job not found: {text}")
    return matches[0]


def set_status(conn: sqlite3.Connection, text: str, status: str) -> sqlite3.Row:
    if status not in STATUSES:
        raise ValueError(f"status must be one of: {', '.join(STATUSES)}")
    job = find(conn, text)
    with conn:
        conn.execute("UPDATE jobs SET status = ?, updated_at = ? WHERE uid = ?", (status, now(), job["uid"]))
        conn.execute("INSERT INTO history (uid, status, at) VALUES (?, ?, ?)", (job["uid"], status, now()))
    return job


def add_note(conn: sqlite3.Connection, text: str, note: str) -> sqlite3.Row:
    job = find(conn, text)
    line = f"{datetime.now():%Y-%m-%d}: {note}"
    with conn:
        conn.execute("UPDATE jobs SET notes = ? WHERE uid = ?",
                     (f"{job['notes']}\n{line}" if job["notes"] else line, job["uid"]))
    return job


def with_status(conn: sqlite3.Connection, status: str) -> list:
    return conn.execute("""SELECT * FROM jobs WHERE status = ? AND source <> 'demo'
                           ORDER BY COALESCE(score, 0) DESC, first_seen DESC""", (status,)).fetchall()


def seen_on(conn: sqlite3.Connection, day: str) -> list:
    return conn.execute("SELECT * FROM jobs WHERE substr(first_seen, 1, 10) = ?", (day,)).fetchall()


def history_of(conn: sqlite3.Connection, uid: str) -> list:
    return conn.execute("SELECT status, at FROM history WHERE uid = ? ORDER BY at", (uid,)).fetchall()


def to_follow_up(conn: sqlite3.Connection, days: int) -> list:
    """Applications still at 'applied' with no news for this many days."""
    return conn.execute("""
        SELECT jobs.*, MAX(history.at) AS applied_at
        FROM jobs JOIN history ON history.uid = jobs.uid AND history.status = 'applied'
        WHERE jobs.status = 'applied'
        GROUP BY jobs.uid HAVING applied_at < ? ORDER BY applied_at""", (days_ago(days),)).fetchall()


def report(conn: sqlite3.Connection) -> dict:
    counts = {row["status"]: row["total"] for row in conn.execute(
        "SELECT status, COUNT(*) AS total FROM jobs WHERE source <> 'demo' GROUP BY status")}
    # Count from history: a job rejected after an interview still reached interview.
    reached = {row["status"]: row["total"] for row in conn.execute(
        "SELECT status, COUNT(DISTINCT uid) AS total FROM history GROUP BY status")}
    by_source = conn.execute("""
        SELECT jobs.source, COUNT(DISTINCT CASE WHEN history.status = 'applied' THEN jobs.uid END) AS applied,
               COUNT(DISTINCT CASE WHEN history.status = 'interview' THEN jobs.uid END) AS interviews
        FROM jobs JOIN history ON history.uid = jobs.uid GROUP BY jobs.source HAVING applied > 0""").fetchall()
    return {"counts": counts, "reached": reached, "by_source": by_source}
