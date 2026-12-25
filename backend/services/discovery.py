"""Running a saved search with the existing engine, and recording what happened."""

from __future__ import annotations

import contextlib
import logging
import threading
from dataclasses import replace

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from jobhunt import sort_jobs
from jobhunt_core import rules, sources, storage
from jobhunt_core.config import Settings, env, env_list, load_settings
from jobhunt_core.net import RequestFailed

from ..db import Database
from ..models import DiscoveryRun, Job, JobSearch
from .enrich import enrich_pending
from .matching import read_ahead, warm
from .sponsorship import RegisterFile

log = logging.getLogger("jobhunt.discovery")
SOURCES = ("adzuna", "reed", "greenhouse", "lever")
_starting = threading.Lock()


class AlreadyRunning(Exception):
    pass


def has_key(source: str) -> bool:
    """Whether .env has what this source needs. Company boards need no key."""
    return {"adzuna": bool(env("ADZUNA_APP_ID") and env("ADZUNA_APP_KEY")), "reed": bool(env("REED_API_KEY"))}.get(source, True)


def usable_sources(search: JobSearch) -> list:
    has_target = {"adzuna": search.terms, "reed": search.terms,
                  "greenhouse": search.greenhouse_boards, "lever": search.lever_sites}
    return [name for name in SOURCES if name in search.sources and has_key(name) and has_target[name]]


def default_search() -> JobSearch:
    """The search described by .env, so the browser starts from what the command line uses."""
    settings = load_settings()
    return JobSearch(name="My search", terms=settings.terms, location=settings.location, distance=settings.distance,
                     max_days=settings.max_days, max_years=settings.max_years, need_sponsorship=settings.need_sponsorship,
                     sources=list(SOURCES), greenhouse_boards=settings.greenhouse_boards, lever_sites=settings.lever_sites,
                     board_titles=settings.board_titles, updated_at=storage.now())


def to_settings(search: JobSearch) -> Settings:
    return replace(
        load_settings(), terms=search.terms, location=search.location, distance=search.distance, max_days=search.max_days,
        max_years=search.max_years, need_sponsorship=search.need_sponsorship, sources=usable_sources(search),
        greenhouse_boards=search.greenhouse_boards, lever_sites=search.lever_sites, board_titles=search.board_titles,
        board_locations=env_list("BOARD_LOCATIONS", [search.location, "United Kingdom", "UK"]))


def start(session: Session, search: JobSearch) -> DiscoveryRun:
    with _starting:
        if session.scalar(select(DiscoveryRun.id).where(DiscoveryRun.status == "running")):
            raise AlreadyRunning
        run = DiscoveryRun(search_id=search.id, search_name=search.name, status="running",
                           started_at=storage.now(), problems=[])
        session.add(run)
        session.commit()
    return run


def close_interrupted(session: Session) -> None:
    """A run still marked as running at start-up was cut off when the server stopped."""
    session.execute(update(DiscoveryRun).where(DiscoveryRun.status == "running").values(
        status="failed", finished_at=storage.now(), problems=["The server stopped before this search finished."]))
    session.commit()


def execute(database: Database, register_file: RegisterFile, run_id: int) -> None:
    """Do the search. This runs after the request has been answered, so it must record every failure."""
    with database.session() as session:
        run = session.get(DiscoveryRun, run_id)
        problems: list = []
        try:
            _search(database, session, register_file, run, problems)
            run.status = "partial" if problems else "succeeded"
        except (RequestFailed, RuntimeError, ValueError) as error:
            session.rollback()
            problems.append(str(error))
            run.status = "failed"
        except Exception:
            log.exception("discovery run %s failed", run_id)
            session.rollback()
            problems.append("Unexpected error. The server log has the details.")
            run.status = "failed"
        run.problems, run.finished_at = problems, storage.now()
        session.commit()
        adverts = read_ahead(session)
    warm(adverts)


def _search(database: Database, session: Session, register_file: RegisterFile, run: DiscoveryRun, problems: list) -> None:
    settings = to_settings(session.get(JobSearch, run.search_id))
    found, source_problems = sources.fetch_all(settings)
    problems += source_problems
    if settings.need_sponsorship:
        problem = register_file.refresh()
        problems += [problem] if problem else []
    run.found, run.updated = len(found), update_known(session, found)
    session.commit()
    with contextlib.closing(storage.connect(database.path)) as conn:
        fresh, run.repeated = storage.only_new(conn, found)
        run.added, run.hidden = sort_jobs(conn, fresh, settings, register_file.load(), problems, live=True)
    enrich_pending(session)


def update_known(session: Session, found: list) -> int:
    """Refresh adverts we already have. Returns how many had changed."""
    by_uid, changed = {job["uid"]: job for job in found}, 0
    uids = list(by_uid)
    for start_at in range(0, len(uids), 500):
        for job in session.scalars(select(Job).where(Job.uid.in_(uids[start_at:start_at + 500]))):
            new, before = by_uid[job.uid], (job.salary, job.closes, job.description)
            job.last_seen_at = storage.now()
            job.salary, job.closes = new["salary"] or job.salary, new["closes"] or job.closes
            # A search result with only the start of an advert must not replace the full text.
            if new["description"] and (new["full_text"] or not job.full_text):
                job.description, job.full_text = new["description"], int(new["full_text"])
            if (job.salary, job.closes, job.description) != before:
                job.sponsorship, job.sponsorship_note = rules.read_sponsorship(job.description or "")
                job.sponsorship_checked_at, job.updated_at, job.enriched_at = storage.now(), storage.now(), None
                changed += 1
    return changed
