"""Moving jobs through the pipeline and keeping the timeline."""

from __future__ import annotations

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from jobhunt_core.storage import now

from ..models import Activity, Application, FollowUp, Job, history

STAGES = ("shortlisted", "preparing", "applied", "assessment", "interview", "offer", "rejected", "withdrawn")
SUBMITTED = ("applied", "assessment", "interview", "offer", "rejected")
WAITING = "applied"


def set_stage(session: Session, job: Job, stage: str) -> None:
    """Change the stage and record it, in the same transaction. The caller commits."""
    if job.status == stage:
        return
    job.status, job.updated_at = stage, now()
    session.execute(insert(history).values(uid=job.uid, status=stage, at=now()))
    if stage in STAGES:
        details = details_of(session, job)
        if stage == "applied" and not details.applied_on:
            details.applied_on = now()[:10]


def details_of(session: Session, job: Job) -> Application:
    """The command line can move a job without creating this row, so make it when it is needed."""
    details = session.get(Application, job.uid)
    if not details:
        details = Application(job_uid=job.uid)
        session.add(details)
        session.flush()
    return details


def record(session: Session, uid: str, text: str) -> None:
    session.add(Activity(job_uid=uid, text=text, at=now()))


def applied_dates(session: Session) -> dict:
    """When each job was applied for: the date you entered, or the day its stage changed."""
    dates = {}
    for uid, at in session.execute(select(history.c.uid, history.c.at).where(history.c.status == "applied").order_by(history.c.at)):
        dates[uid] = at[:10]
    for uid, day in session.execute(select(Application.job_uid, Application.applied_on).where(Application.applied_on.is_not(None))):
        dates[uid] = day
    return dates


def timeline(session: Session, job: Job) -> list:
    entries = [{"at": job.first_seen, "kind": "stage", "text": "discovered"}]
    entries += [{"at": at, "kind": "stage", "text": status} for status, at in
                session.execute(select(history.c.status, history.c.at).where(history.c.uid == job.uid))]
    entries += [{"at": item.at, "kind": "activity", "text": item.text}
                for item in session.scalars(select(Activity).where(Activity.job_uid == job.uid))]
    return sorted(entries, key=lambda entry: entry["at"], reverse=True)


def follow_ups(session: Session, uid: str) -> list:
    return list(session.scalars(select(FollowUp).where(FollowUp.job_uid == uid)
                                .order_by(FollowUp.done_at.is_not(None), FollowUp.due_on)))
