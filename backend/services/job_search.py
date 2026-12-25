"""Searching the jobs already in the database. Used by the Discover page and by the assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Job
from . import present
from .matching import Matcher
from .skills import PATTERNS, canonical, skills_in


@dataclass
class Filters:
    view: str = "open"  # open, saved, hidden, all
    q: str = ""
    company: str = ""
    location: str = ""
    skill: str = ""
    source: str = ""
    level: str = ""  # several values can be separated by commas, here and in the next two
    work_mode: str = ""
    sponsorship: str = ""
    licensed: bool = False
    salary_min: int | None = None
    days: int | None = None
    sort: str = "newest"  # newest, match, salary, closing
    title: str = ""  # words that must all be in the title


def find(session: Session, matcher: Matcher, by: Filters, page: int = 1, page_size: int = 20) -> dict:
    query = select(Job)
    if by.view == "open":
        query = query.where(Job.status == "new")
    elif by.view == "saved":
        query = query.where(Job.saved_at.is_not(None))
    elif by.view == "hidden":
        query = query.where(Job.status.in_(["filtered", "archived"]))
    for word in by.q.split():
        query = query.where(or_(*(column.icontains(word, autoescape=True) for column in (Job.title, Job.company, Job.description))))
    for word in by.title.split():
        query = query.where(Job.title.icontains(word, autoescape=True))
    for column, value in ((Job.company, by.company), (Job.location, by.location)):
        if value.strip():
            query = query.where(column.icontains(value.strip(), autoescape=True))
    for column, value in ((Job.source, by.source), (Job.level, by.level), (Job.work_mode, by.work_mode), (Job.sponsorship, by.sponsorship)):
        if value:
            query = query.where(column.in_(value.split(",")))
    if by.licensed:
        query = query.where(Job.licence == "licensed")
    if by.salary_min:
        query = query.where(Job.salary_max >= by.salary_min)
    if by.days:
        query = query.where(func.coalesce(func.nullif(Job.posted, ""), Job.first_seen) >= (date.today() - timedelta(days=by.days)).isoformat())
    if by.skill.strip():
        query = query.where(Job.description.icontains(by.skill.strip(), autoescape=True) if canonical(by.skill) not in PATTERNS
                            else Job.uid.in_(_with_skill(session, query, canonical(by.skill))))
    start = (page - 1) * page_size
    if by.sort == "match":
        # The score depends on the profile, so it is worked out here and not stored.
        ranked = [present.summary(job, matcher) for job in session.scalars(query.order_by(Job.first_seen.desc(), Job.uid))]
        ranked.sort(key=lambda job: -1 if not job["match"] or job["match"]["score"] is None else job["match"]["score"], reverse=True)
        return {"items": ranked[start:start + page_size], "total": len(ranked), "page": page, "page_size": page_size}
    order = {
        "newest": [func.coalesce(func.nullif(Job.posted, ""), Job.first_seen).desc()],
        "salary": [Job.salary_max.is_(None), Job.salary_max.desc()],
        "closing": [func.coalesce(Job.closes, "") < date.today().isoformat(), Job.closes],
    }[by.sort]
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.scalars(query.order_by(*order, Job.uid).offset(start).limit(page_size))
    return {"items": [present.summary(job, matcher) for job in rows], "total": total, "page": page, "page_size": page_size}


def _with_skill(session, query, name: str) -> list:
    """Searching for 'Java' as plain text would also find JavaScript, so use the skill patterns."""
    rows = session.execute(query.with_only_columns(Job.uid, Job.title, Job.description))
    return [uid for uid, title, text in rows if name in skills_in(f"{title}\n{text or ''}")]
