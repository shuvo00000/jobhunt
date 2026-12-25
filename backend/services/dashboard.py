"""Everything the overview page shows, counted from the database."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from jobhunt_core.config import load_settings

from ..models import AgentRun, Application, Approval, DiscoveryRun, FollowUp, Job
from .applications import STAGES, SUBMITTED, WAITING, applied_dates

NEW_FOR_DAYS, AHEAD_DAYS, CHART_WEEKS = 7, 14, 8


def build(session: Session) -> dict:
    today = date.today()
    counts = dict(session.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    fresh = session.scalar(select(func.count()).select_from(Job).where(
        Job.status == "new", Job.first_seen >= (today - timedelta(days=NEW_FOR_DAYS)).isoformat()))
    applied = applied_dates(session)
    upcoming, attention = _dates(session, today, applied)
    metrics = {
        "discovered": sum(counts.values()), "new": fresh, "hidden": counts.get("filtered", 0),
        "submitted": sum(counts.get(stage, 0) for stage in SUBMITTED),
        **{stage: counts.get(stage, 0) for stage in STAGES},
        "follow_ups": sum(item["kind"] == "follow-up" for item in upcoming + attention),
    }
    return {
        "metrics": metrics, "pipeline": [{"stage": stage, "count": counts.get(stage, 0)} for stage in STAGES],
        "activity": _weekly(applied, today), "upcoming": upcoming, "attention": attention,
        "runs": list(session.scalars(select(DiscoveryRun).order_by(DiscoveryRun.id.desc()).limit(5))),
        "agent_runs": list(session.scalars(select(AgentRun).order_by(AgentRun.id.desc()).limit(5))),
        "approvals": session.scalar(select(func.count()).select_from(Approval).where(Approval.status == "pending")),
        "summary": _summary(metrics, upcoming, attention),
    }


def _dates(session: Session, today: date, applied: dict) -> tuple:
    """Split dated things into what is coming up and what already needs a decision."""
    items = []

    def add(job: Job, kind: str, day: str, text: str) -> None:
        items.append({"uid": job.uid, "title": job.title, "company": job.company or "", "kind": kind, "date": day, "text": text})

    for item, job in session.execute(select(FollowUp, Job).join(Job, Job.uid == FollowUp.job_uid).where(
            FollowUp.done_at.is_(None), Job.status.in_(STAGES))):
        add(job, "follow-up", item.due_on, item.note)
    open_stages = ("shortlisted", "preparing")
    rows = session.execute(select(Job, Application).outerjoin(Application, Application.job_uid == Job.uid).where(
        Job.status.in_(STAGES) | (Job.saved_at.is_not(None) & (Job.status == "new"))))
    quiet_days = load_settings().follow_up_days
    for job, details in rows:
        deadline = (details and details.deadline) or job.closes
        if deadline and job.status in (*open_stages, "new"):
            add(job, "deadline", deadline, "Application deadline")
        if details and details.deadline and job.status == "assessment":
            add(job, "deadline", details.deadline, "Assessment deadline")
        if details and details.interview_at and job.status == "interview" and details.interview_at[:10] >= today.isoformat():
            add(job, "interview", details.interview_at, "Interview")
        sent = applied.get(job.uid)
        if job.status == WAITING and sent and (today - date.fromisoformat(sent)).days >= quiet_days:
            add(job, "no reply", sent, f"No reply {(today - date.fromisoformat(sent)).days} days after applying")
    items.sort(key=lambda item: item["date"])
    limit = (today + timedelta(days=AHEAD_DAYS)).isoformat()
    attention = [item for item in items if item["date"][:10] < today.isoformat()]
    return [item for item in items if today.isoformat() <= item["date"][:10] <= limit], attention


def _weekly(applied: dict, today: date) -> list:
    monday = today - timedelta(days=today.weekday())
    weeks = [monday - timedelta(weeks=back) for back in range(CHART_WEEKS - 1, -1, -1)]
    totals = Counter()
    for day in applied.values():
        sent = date.fromisoformat(day)
        totals[sent - timedelta(days=sent.weekday())] += 1
    return [{"week": week.isoformat(), "applications": totals[week]} for week in weeks]


def _summary(metrics: dict, upcoming: list, attention: list) -> str:
    """Plain sentences built from the counts. No AI is involved."""
    if not metrics["discovered"]:
        return ""
    parts = [f"{_count(metrics['new'], 'unreviewed job')} from the last {NEW_FOR_DAYS} days."]
    if attention:
        parts.append(f"{_count(len(attention), 'item')} {'needs' if len(attention) == 1 else 'need'} attention, "
                     f"starting with {attention[0]['title']}.")
    if upcoming:
        parts.append(f"{_count(len(upcoming), 'date')} coming up in the next {AHEAD_DAYS} days.")
    preparing = metrics["shortlisted"] + metrics["preparing"]
    if preparing:
        parts.append(f"{_count(preparing, 'application')} not sent yet.")
    return " ".join(parts)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"
