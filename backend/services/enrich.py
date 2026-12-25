"""Work out filterable facts from an advert: work mode, level, contract type and salary.

Each one is empty when the advert does not say. Nothing is guessed.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core.storage import now

from ..models import Job

LEVELS = [  # the first match in the title wins
    ("internship", r"\bintern(?:ship)?s?\b|\bplacement\b"),
    ("senior", r"\b(?:senior|sr|lead|principal|staff|head|manager|director|architect)\b"),
    ("graduate", r"\bgrad(?:uate)?s?\b"),
    ("junior", r"\b(?:junior|jr)\b"),
    ("entry", r"\b(?:entry[\s-]level|trainee|apprentice\w*)\b"),
]
LEVELS_IN_TEXT = [
    ("graduate", r"\b(?:graduate\s+(?:role|programme|program|scheme|position)|recent\s+graduates?)\b"),
    ("entry", r"\bentry[\s-]level\b"),
]
HYBRID = re.compile(r"\bhybrid\s+(?:work\w*|role|model|position|policy|pattern|environment)|\bhybrid\b(?=\s*(?:[,.;:)|\n-]|$))", re.I)
REMOTE = re.compile(r"\b(?:fully|100%)[\s-]remote|\bremote[\s-]first|\bremote\s+(?:role|position|job)|\bwork\s+from\s+anywhere", re.I)
ONSITE = re.compile(r"\b(?:office|site)[\s-]based\b|\bfully\s+on-?site\b|\bon-?site\s+(?:role|position)\b|\b(?:five|5)\s+days\s+(?:a|per)\s+week\s+in\s+the\s+office", re.I)
CONTRACTS = [
    ("internship", r"\bintern(?:ship)?\b"), ("fixed term", r"\bfixed[\s-]term\b"),
    ("part time", r"\bpart[\s-]time\s+(?:role|position|job|contract)\b"), ("contract", r"\b(?:contract\s+(?:role|position)|\d+[\s-]months?\s+contract)\b"),
    ("permanent", r"\bpermanent\s+(?:role|position|contract|job|employment)\b|\bpermanent\b(?=\s*(?:[,.;|\n]|$))"),
]


def level(title: str, description: str) -> str:
    return _first(LEVELS, title) or _first(LEVELS_IN_TEXT, description)


def work_mode(title: str, location: str, description: str) -> str:
    heading = f"{title} {location}"
    if re.search(r"\bhybrid\b", heading, re.I):
        return "hybrid"
    if re.search(r"\bremote\b", heading, re.I):
        return "remote"
    for name, pattern in (("hybrid", HYBRID), ("remote", REMOTE), ("onsite", ONSITE)):
        if pattern.search(description):
            return name
    return ""


# Only a range counts. A single amount is as likely to be a training budget or a bonus.
SALARY_IN_TEXT = re.compile(r"£\s?(\d{2,3})(?:,000|,(\d{3})|k)\s*(?:-|\u2013|\u2014|to)\s*£?\s?(\d{2,3})(?:,000|,(\d{3})|k)\b", re.I)


def salary_in_advert(description: str) -> str:
    match = SALARY_IN_TEXT.search(description)
    if not match:
        return ""
    low, high = (int(match[part]) * 1000 + int(match[part + 1] or 0) for part in (1, 3))
    return f"£{low:,} to £{high:,} (from the advert text)" if low <= high else ""


def salary_range(text: str) -> tuple:
    """Yearly amounts only. A day rate of £300 must not look like a £300 salary."""
    amounts = [int(value.replace(",", "")) for value in re.findall(r"£\s?(\d[\d,]*)", text)]
    yearly = [amount for amount in amounts if amount >= 10_000]
    return (min(yearly), max(yearly)) if yearly else (None, None)


def enrich(job: Job) -> None:
    title, description = job.title, job.description or ""
    job.level = level(title, description)
    job.work_mode = work_mode(title, job.location or "", description)
    job.employment_type = _first(CONTRACTS, f"{title}\n{description}")
    job.salary = job.salary or salary_in_advert(description)
    job.salary_min, job.salary_max = salary_range(job.salary or "")
    job.enriched_at = now()


def enrich_pending(session: Session) -> None:
    """Fill in jobs that have no facts yet, including any the command line added."""
    for job in session.scalars(select(Job).where(Job.enriched_at.is_(None))):
        enrich(job)
    session.commit()


def _first(patterns: list, text: str) -> str:
    return next((name for name, pattern in patterns if re.search(pattern, text, re.I)), "")
