"""The tools agents work with. Every call is written to the log of the step."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core.net import RequestFailed
from jobhunt_core.storage import now

from ..ai import interviewer, job_review, providers
from ..db import Database
from ..models import AgentRun, AgentStep, Approval, CandidateProfile, DiscoveryRun, Document, InterviewSession, Job, JobSearch, OWNER
from ..services import dashboard, discovery, drafting, gaps, similarity, sponsorship, strategy
from ..services.matching import Matcher
from ..services.sponsorship import RegisterFile

ASK_AGAIN_DAYS = 14  # how long a "no" to a follow-up is respected


class Cancelled(Exception):
    """The person stopped the run."""


class RetryLater(Exception):
    """Something outside went wrong that may work in a moment."""


class CannotContinue(Exception):
    """Trying again would not help. The message says what is missing."""


@dataclass
class Context:
    """What a tool needs to know about the run it is part of."""
    session: Session
    database: Database
    register: RegisterFile
    run: AgentRun
    step: AgentStep
    model: providers.Provider | None = None
    _matcher: Matcher | None = field(default=None, repr=False)

    def log(self, text: str) -> None:
        self.step.log = [*self.step.log, {"at": now(), "text": text[:500]}][-200:]
        self.session.commit()

    def stop_if_cancelled(self) -> None:
        """Called before every tool. The commit matters: an open change would lock the database while the tool works."""
        self.session.commit()
        self.session.refresh(self.run, ["status"])
        if self.run.status == "cancelling":
            raise Cancelled

    @property
    def matcher(self) -> Matcher:
        if not self._matcher:
            profile = self.session.get(CandidateProfile, OWNER)
            self._matcher = Matcher(profile, similarity.ranks(self.session, profile) if profile else None)
        return self._matcher


def search_boards(ctx: Context, search_id: int | None) -> dict:
    """Search the job boards with a saved search, and store what is new"""
    search = ctx.session.get(JobSearch, search_id) if search_id else None
    if not search:
        raise CannotContinue("The saved search no longer exists")
    if not discovery.usable_sources(search):
        raise CannotContinue(f"The search '{search.name}' has no source it can use. Add a company board or an API key")
    try:
        started = discovery.start(ctx.session, search)
    except discovery.AlreadyRunning:
        raise RetryLater("Another search is already running") from None
    discovery.execute(ctx.database, ctx.register, started.id)
    ctx.session.expire_all()  # the search used its own connection
    result = ctx.session.get(DiscoveryRun, started.id)
    if result.status == "failed":
        raise RetryLater("; ".join(result.problems) or "The search failed")
    new = ctx.session.scalars(select(Job.uid).where(Job.first_seen >= result.started_at, Job.status == "new", Job.source != "manual")).all()
    ctx.log(f"Searched with '{search.name}': {result.found} found, {result.added} new, {result.hidden} hidden by filters")
    return {"found": result.found, "added": result.added, "hidden": result.hidden, "updated": result.updated, "problems": result.problems, "new_uids": list(new)}


def check_sponsorship(ctx: Context, uid: str) -> dict:
    """Read an advert's sponsorship wording and look the employer up on the register"""
    job = _job(ctx, uid)
    before = (job.sponsorship, job.licence)
    problems = sponsorship.recheck(ctx.session, job, ctx.register)
    discovery.enrich_pending(ctx.session)
    if (job.sponsorship, job.licence) != before:
        ctx.log(f"{_name(job)}: now '{sponsorship.explain(job)['label']}', {job.licence or 'not checked'} on the register")
    if job.source == "reed":
        time.sleep(0.2)  # be polite to the job board
    return {"status": job.sponsorship or "", "licence": job.licence or "", "problems": problems}


def score_job(ctx: Context, uid: str) -> dict | None:
    """Score one job against the profile, with reasons"""
    job = _job(ctx, uid)
    result = ctx.matcher.match(job)
    return result and {**{name: result[name] for name in ("score", "why", "blockers")}, "salary_max": job.salary_max, "title": job.title, "company": job.company or ""}


def unreviewed_jobs(ctx: Context) -> list:
    """List jobs you have not reviewed and that were never suggested before"""
    asked = select(Approval.job_uid).where(Approval.kind == "shortlist", Approval.job_uid.is_not(None))
    return list(ctx.session.scalars(select(Job.uid).where(Job.status == "new", Job.uid.not_in(asked)).order_by(Job.first_seen.desc()).limit(2000)))


def review_with_ai(ctx: Context, uid: str) -> bool:
    """Ask the AI model for a written review of one job"""
    job = _job(ctx, uid)
    if not ctx.model:
        raise CannotContinue("No AI model is available")
    started = time.monotonic()
    job_review.review(ctx.session, job, ctx.matcher, ctx.model)
    ctx.log(f"AI review of {_name(job)} took {time.monotonic() - started:.0f} seconds")
    return True


def draft_document(ctx: Context, uid: str, kind: str, use_ai: bool) -> int:
    """Draft a CV or cover letter from the profile only"""
    job = _job(ctx, uid)
    done = ctx.session.scalar(select(Document.id).where(Document.job_uid == uid, Document.kind == kind, Document.created_at >= ctx.run.created_at))
    if done:  # this step was interrupted after it had written this one
        return done
    document = drafting.draft(ctx.session, job, ctx.matcher, kind, ctx.model if use_ai else None)
    ctx.log(f"{drafting.NAMES[kind]} drafted for {_name(job)}, {'from your own words' if document.written_by == 'rules' else f'worded with {document.written_by}'}")
    return document.id


def application_dates(ctx: Context) -> dict:
    """Look for silent applications, deadlines, interviews and follow-ups"""
    data = dashboard.build(ctx.session)
    return {"attention": data["attention"], "upcoming": data["upcoming"]}


def interviews_without_practice(ctx: Context) -> list:
    """List interviews that you have not practised for"""
    practised = select(InterviewSession.job_uid).where(InterviewSession.job_uid.is_not(None))
    jobs = ctx.session.scalars(select(Job).where(Job.status == "interview", Job.uid.not_in(practised)))
    return [{"uid": job.uid, "title": job.title, "company": job.company or ""} for job in jobs]


def create_practice(ctx: Context, uid: str, use_ai: bool) -> int:
    """Make a practice interview for one job"""
    job = _job(ctx, uid)
    done = ctx.session.scalar(select(InterviewSession.id).where(InterviewSession.job_uid == uid, InterviewSession.created_at >= ctx.run.created_at))
    if done:  # this step was interrupted after it had made the session
        return done
    session = interviewer.create(ctx.session, job, ctx.matcher, ["technical", "behavioural", "project"], 8, ctx.model if use_ai else None)
    ctx.log(f"Practice interview with {len(session.questions)} questions for {_name(job)}")
    return session.id


def read_outcomes(ctx: Context) -> dict:
    """Count how your applications and practice interviews went"""
    return {"outcomes": strategy.outcomes(ctx.session, ctx.matcher), "practice": strategy.practice(ctx.session)}


def read_gaps(ctx: Context) -> list:
    """Find the skills that suitable jobs ask for and your profile lacks"""
    return gaps.find_gaps(ctx.session, ctx.matcher)["gaps"] if ctx.matcher.ready else []


def set_priorities(ctx: Context) -> list:
    """Work out what is most pressing this week"""
    return strategy.priorities(ctx.session, ctx.matcher)


def propose(ctx: Context, kind: str, uid: str, title: str, reason: str, details: dict) -> bool:
    """Ask you to approve something. Nothing happens until you do"""
    same = select(Approval).where(Approval.kind == kind, Approval.job_uid == uid)
    recent = (datetime.now() - timedelta(days=ASK_AGAIN_DAYS)).isoformat(timespec="seconds")
    if ctx.session.scalar(same.where((Approval.status == "pending") | (Approval.created_at >= recent)).limit(1)):
        return False  # already asked
    ctx.session.add(Approval(run_id=ctx.run.id, kind=kind, job_uid=uid, title=title, reason=reason, details=details, status="pending", created_at=now()))
    ctx.log(f"Asked you: {title}")
    return True


TOOLS = {tool.__name__: tool for tool in (search_boards, check_sponsorship, score_job, unreviewed_jobs, review_with_ai, draft_document, application_dates,
                                           interviews_without_practice, create_practice, read_outcomes, read_gaps, set_priorities, propose)}


class Toolbox:
    """Only the tools an agent is allowed to use. Asking for any other is an error."""

    def __init__(self, context: Context, allowed: tuple):
        self._context, self._allowed = context, allowed

    def __getattr__(self, name: str):
        if name not in self._allowed:
            raise PermissionError(f"This agent may not use '{name}'")

        def call(*args, **kwargs):
            self._context.stop_if_cancelled()
            try:
                return TOOLS[name](self._context, *args, **kwargs)
            except (RequestFailed, providers.AIFailed) as error:
                raise RetryLater(str(error)) from None
        return call


def _job(ctx: Context, uid: str) -> Job:
    job = ctx.session.get(Job, uid)
    if not job:
        raise CannotContinue("This job is no longer in the database")
    return job


def _name(job: Job) -> str:
    return f"{job.title} at {job.company or 'an unnamed employer'}"
