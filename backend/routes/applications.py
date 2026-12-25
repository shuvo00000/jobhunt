from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from jobhunt_core import register as sponsor_register
from jobhunt_core import rules, storage

from ..deps import JobDep, MatcherDep, RegisterDep, SessionDep
from ..models import Application, FollowUp, Job, history
from ..schemas import (ApplicationDetail, ApplicationIn, ApplicationPatch, ApplicationSummary, FollowUpIn, FollowUpOut,
                       FollowUpPatch, NoteIn)
from ..services import applications, enrich, present

router = APIRouter(prefix="/api", tags=["applications"])
LABELS = {"applied_on": "Application date", "deadline": "Deadline", "interview_at": "Interview",
          "contact_name": "Contact name", "contact_email": "Contact email"}


@router.get("/applications", response_model=list[ApplicationSummary])
def list_applications(session: SessionDep, matcher: MatcherDep, q: Annotated[str, Query(max_length=200)] = "",
                      stage: str = "", sort: Literal["moved", "deadline", "company"] = "moved"):
    stages = [name for name in stage.split(",") if name in applications.STAGES] if stage else applications.STAGES
    moved = select(history.c.uid, func.max(history.c.at).label("at")).group_by(history.c.uid).subquery()
    due = select(FollowUp.job_uid, func.min(FollowUp.due_on).label("due")).where(
        FollowUp.done_at.is_(None)).group_by(FollowUp.job_uid).subquery()
    query = (select(Job, Application, moved.c.at, due.c.due).outerjoin(Application, Application.job_uid == Job.uid)
             .outerjoin(moved, moved.c.uid == Job.uid).outerjoin(due, due.c.job_uid == Job.uid).where(Job.status.in_(stages)))
    for word in q.split():
        query = query.where(Job.title.icontains(word, autoescape=True) | Job.company.icontains(word, autoescape=True))
    items = [_summary(*row, matcher) for row in session.execute(query)]
    if sort == "company":
        return sorted(items, key=lambda item: item["company"].lower())
    if sort == "deadline":
        return sorted(items, key=lambda item: item["deadline"] or "9999")
    return sorted(items, key=lambda item: item["moved_at"], reverse=True)


@router.post("/applications", response_model=ApplicationDetail, status_code=201)
def create_application(body: ApplicationIn, session: SessionDep, matcher: MatcherDep, register: RegisterDep):
    if bool(body.job_uid) == bool(body.job):
        raise HTTPException(422, "Send either job_uid or job")
    if body.job:
        job = _manual_job(body.job, register)
        session.add(job)
        session.flush()
    else:
        job = session.get(Job, body.job_uid)
        if not job:
            raise HTTPException(404, "Job not found")
        if job.status in applications.STAGES:
            raise HTTPException(409, "This job is already in your applications")
        if job.status == "filtered":
            job.verdict = None
    applications.set_stage(session, job, body.stage)
    session.commit()
    return _detail(session, job, matcher)


def _manual_job(entered, register) -> Job:
    data = {"title": entered.title, "company": entered.company, "description": entered.description}
    rules.label_sponsorship(data)
    sponsor_register.label_licence(data, register.load())
    job = Job(uid=f"manual:{uuid4().hex[:12]}", source="manual", location=entered.location, url=entered.url, posted="",
              status="new", first_seen=storage.now(), updated_at=storage.now(), full_text=int(bool(entered.description)),
              same_job=storage.same_job_key(data), sponsorship_checked_at=storage.now(), **data)
    enrich.enrich(job)
    return job


@router.get("/applications/{uid}", response_model=ApplicationDetail)
def get_application(job: JobDep, session: SessionDep, matcher: MatcherDep):
    _must_be_application(job)
    return _detail(session, job, matcher)


@router.patch("/applications/{uid}", response_model=ApplicationDetail | None)
def update_application(body: ApplicationPatch, job: JobDep, session: SessionDep, matcher: MatcherDep):
    """Returns null when the job was moved back to discovered, because it is no longer an application."""
    _must_be_application(job)
    changes = body.model_dump(exclude_unset=True)
    stage = changes.pop("stage", None)
    details = applications.details_of(session, job)
    for name, value in changes.items():
        if name == "interview_at" and value:
            value = value.replace(tzinfo=None).isoformat(timespec="minutes")
        elif isinstance(value, date):
            value = value.isoformat()
        if (getattr(details, name) or None) != (value or None):
            setattr(details, name, value or None)
            applications.record(session, job.uid, f"{LABELS[name]} set to {value.replace('T', ' ')}" if value else f"{LABELS[name]} cleared")
    if stage:
        applications.set_stage(session, job, "new" if stage == "discovered" else stage)
    session.commit()
    return None if stage == "discovered" else _detail(session, job, matcher)


@router.post("/applications/{uid}/notes", response_model=ApplicationDetail, status_code=201)
def add_note(body: NoteIn, job: JobDep, session: SessionDep, matcher: MatcherDep):
    _must_be_application(job)
    line = f"{date.today()}: {body.text}"  # the same format as jobhunt.py --note
    job.notes = f"{job.notes}\n{line}" if job.notes else line
    applications.record(session, job.uid, "Note added")
    session.commit()
    return _detail(session, job, matcher)


@router.post("/applications/{uid}/follow-ups", response_model=ApplicationDetail, status_code=201)
def add_follow_up(body: FollowUpIn, job: JobDep, session: SessionDep, matcher: MatcherDep):
    _must_be_application(job)
    session.add(FollowUp(job_uid=job.uid, due_on=body.due_on.isoformat(), note=body.note, created_at=storage.now()))
    applications.record(session, job.uid, f"Follow-up planned for {body.due_on}: {body.note}")
    session.commit()
    return _detail(session, job, matcher)


@router.patch("/follow-ups/{follow_up_id}", response_model=FollowUpOut)
def update_follow_up(follow_up_id: int, body: FollowUpPatch, session: SessionDep):
    item = session.get(FollowUp, follow_up_id)
    if not item:
        raise HTTPException(404, "Follow-up not found")
    if body.done != bool(item.done_at):
        item.done_at = storage.now() if body.done else None
        applications.record(session, item.job_uid, f"Follow-up {'done' if body.done else 'reopened'}: {item.note}")
        session.commit()
    return item


def _must_be_application(job: Job) -> None:
    if job.status not in applications.STAGES:
        raise HTTPException(404, "This job is not in your applications")


def _summary(job: Job, details: Application | None, moved_at: str | None, due: str | None, matcher) -> dict:
    return {**present.summary(job, matcher), "stage": job.status, "applied_on": details and details.applied_on,
            "deadline": (details and details.deadline) or job.closes or None, "interview_at": details and details.interview_at,
            "next_follow_up": due, "moved_at": moved_at or job.updated_at}


def _detail(session, job: Job, matcher) -> dict:
    details, items = session.get(Application, job.uid), applications.follow_ups(session, job.uid)
    due = next((item.due_on for item in items if not item.done_at), None)
    timeline = applications.timeline(session, job)
    moved_at = next(entry["at"] for entry in timeline if entry["kind"] == "stage")
    return {**_summary(job, details, moved_at, due, matcher), "contact_name": (details and details.contact_name) or "",
            "contact_email": (details and details.contact_email) or "", "notes": job.notes or "",
            "description": job.description or "", "follow_ups": items, "timeline": timeline}
