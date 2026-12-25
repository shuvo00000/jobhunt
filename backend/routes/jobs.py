from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from sqlalchemy import select

from jobhunt_core.storage import now

from ..deps import DatabaseDep, JobDep, MatcherDep, RegisterDep, SessionDep
from ..models import DiscoveryRun, JobSearch
from ..ai import job_review, providers
from ..schemas import AnalyseIn, Checked, HiddenIn, JobDetail, JobPage, RunIn, RunOut, SavedIn
from ..services import discovery, job_search, present, sponsorship
from ..services.applications import set_stage

router = APIRouter(prefix="/api", tags=["jobs"])


@router.get("/jobs", response_model=JobPage)
def list_jobs(
    session: SessionDep, matcher: MatcherDep,
    view: Literal["open", "saved", "hidden", "all"] = "open",
    q: Annotated[str, Query(max_length=200)] = "",
    company: Annotated[str, Query(max_length=200)] = "",
    location: Annotated[str, Query(max_length=200)] = "",
    skill: Annotated[str, Query(max_length=100)] = "",
    source: str = "", level: str = "", work_mode: str = "", sponsorship: str = "",
    licensed: bool = False,
    salary_min: Annotated[int | None, Query(ge=0)] = None,
    days: Annotated[int | None, Query(ge=1, le=365)] = None,
    sort: Literal["newest", "match", "salary", "closing"] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Search the jobs already in the database. Finding new ones is POST /api/jobs/search."""
    return job_search.find(session, matcher, job_search.Filters(view, q, company, location, skill, source, level, work_mode, sponsorship, licensed, salary_min, days, sort),
                           page, page_size)


@router.post("/jobs/search", response_model=RunOut, status_code=202)
def search_jobs(body: RunIn, tasks: BackgroundTasks, session: SessionDep, database: DatabaseDep, register: RegisterDep):
    """Start looking for new jobs. Poll GET /api/discovery/runs/{id} for progress."""
    search = session.get(JobSearch, body.search_id)
    if not search:
        raise HTTPException(404, "Search not found")
    if not discovery.usable_sources(search):
        raise HTTPException(400, "This search has no source it can use. Add a company board to it, "
                                 "or put Adzuna or Reed keys in .env and restart JobHunt.")
    try:
        run = discovery.start(session, search)
    except discovery.AlreadyRunning:
        raise HTTPException(409, "A search is already running") from None
    tasks.add_task(discovery.execute, database, register, run.id)
    return run


@router.get("/discovery/runs", response_model=list[RunOut])
def list_runs(session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return session.scalars(select(DiscoveryRun).order_by(DiscoveryRun.id.desc()).limit(limit)).all()


@router.get("/discovery/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, session: SessionDep):
    run = session.get(DiscoveryRun, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@router.get("/jobs/{uid}", response_model=JobDetail)
def job_detail(job: JobDep, matcher: MatcherDep, session: SessionDep):
    return present.detail(session, job, matcher)


@router.post("/jobs/{uid}/save", response_model=JobDetail)
def save_job(body: SavedIn, job: JobDep, matcher: MatcherDep, session: SessionDep):
    job.saved_at = (job.saved_at or now()) if body.saved else None
    session.commit()
    return present.detail(session, job, matcher)


@router.post("/jobs/{uid}/hide", response_model=JobDetail)
def hide_job(body: HiddenIn, job: JobDep, matcher: MatcherDep, session: SessionDep):
    """Hide a job you do not want, or bring back one that was hidden by you or by the filters."""
    if job.status not in {"new", "archived", "filtered"}:
        raise HTTPException(409, "This job is in your applications. Withdraw it there instead.")
    if body.hidden != (job.status != "new"):
        if job.status == "filtered":
            job.verdict = None  # it held the reason for hiding
        set_stage(session, job, "archived" if body.hidden else "new")
        session.commit()
    return present.detail(session, job, matcher)


@router.post("/jobs/{uid}/analyse", response_model=JobDetail)
def analyse_job(body: AnalyseIn, job: JobDep, matcher: MatcherDep, session: SessionDep):
    """Ask the AI model for a written review. The same question is answered from the database, not asked twice."""
    if not matcher.ready:
        raise HTTPException(400, "Add your skills to your profile first, so there is something to compare the job with")
    if not (job.description or "").strip():
        raise HTTPException(400, "This job has no advert text to review")
    try:
        job_review.review(session, job, matcher, providers.current(), body.again)
    except providers.AIUnavailable as error:
        raise HTTPException(503, str(error)) from None
    except providers.AIFailed as error:
        raise HTTPException(502, str(error)) from None
    return present.detail(session, job, matcher)


@router.post("/jobs/{uid}/sponsorship-check", response_model=Checked)
def check_sponsorship(job: JobDep, matcher: MatcherDep, session: SessionDep, register: RegisterDep):
    problems = sponsorship.recheck(session, job, register)
    discovery.enrich_pending(session)
    return {"job": present.detail(session, job, matcher), "problems": problems}
