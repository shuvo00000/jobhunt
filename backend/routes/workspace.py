"""Dashboard, saved searches, profile and settings."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, select

from jobhunt_core.config import load_settings
from jobhunt_core.storage import now

from ..ai import providers
from ..deps import DatabaseDep, MatcherDep, ProfileDep, RegisterDep, SessionDep
from ..models import CandidateProfile, Education, Employment, Job, JobSearch, OWNER, Project
from ..schemas import (AIStatus, Dashboard, EmployerCheck, ProfileIn, ProfileOut, SearchIn, SearchOut, SettingsOut,
                       SkillGaps)
from ..services import dashboard, discovery, gaps, present
from ..services.skills import canonical
from ..services.sponsorship import REGISTER

router = APIRouter(prefix="/api", tags=["workspace"])
KEYS = {"adzuna": ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"], "reed": ["REED_API_KEY"]}


@router.get("/health")
def health(session: SessionDep):
    session.scalar(select(func.count()).select_from(Job))
    return {"status": "ok"}


@router.get("/dashboard", response_model=Dashboard)
def get_dashboard(session: SessionDep, matcher: MatcherDep):
    jobs = list(session.scalars(select(Job).where(Job.status == "new").order_by(Job.first_seen.desc(), Job.posted.desc(), Job.uid)))
    ranked = [item for item in (present.summary(job, matcher) for job in jobs) if item["match"] and item["match"]["score"] is not None]
    ranked.sort(key=lambda item: item["match"]["score"], reverse=True)
    return {**dashboard.build(session), "recent": [present.summary(job, matcher) for job in jobs[:5]],
            "recommended": ranked[:5], "has_profile": matcher.ready}


@router.get("/searches", response_model=list[SearchOut])
def list_searches(session: SessionDep):
    return [_search_out(search) for search in session.scalars(select(JobSearch).order_by(JobSearch.id))]


@router.post("/searches", response_model=SearchOut, status_code=201)
def create_search(body: SearchIn, session: SessionDep):
    search = JobSearch(**body.model_dump(), updated_at=now())
    session.add(search)
    session.commit()
    return _search_out(search)


@router.put("/searches/{search_id}", response_model=SearchOut)
def update_search(search_id: int, body: SearchIn, session: SessionDep):
    search = _get_search(session, search_id)
    for name, value in body.model_dump().items():
        setattr(search, name, value)
    search.updated_at = now()
    session.commit()
    return _search_out(search)


@router.delete("/searches/{search_id}", status_code=204)
def delete_search(search_id: int, session: SessionDep):
    if session.scalar(select(func.count()).select_from(JobSearch)) == 1:
        raise HTTPException(409, "Keep at least one search. You can edit this one instead.")
    session.delete(_get_search(session, search_id))
    session.commit()
    return Response(status_code=204)


def _get_search(session, search_id: int) -> JobSearch:
    search = session.get(JobSearch, search_id)
    if not search:
        raise HTTPException(404, "Search not found")
    return search


def _search_out(search: JobSearch) -> dict:
    return {**{name: getattr(search, name) for name in SearchIn.model_fields}, "id": search.id,
            "usable_sources": discovery.usable_sources(search)}


@router.get("/profile", response_model=ProfileOut)
def read_profile(profile: ProfileDep):
    return profile or ProfileOut(needs_sponsorship=load_settings().need_sponsorship)


@router.put("/profile", response_model=ProfileOut)
def write_profile(body: ProfileIn, profile: ProfileDep, session: SessionDep):
    if not profile:
        profile = CandidateProfile(id=OWNER)
        session.add(profile)
    data = body.model_dump()
    for name, table in (("education", Education), ("employment", Employment), ("projects", Project)):
        rows = data.pop(name)
        for row in rows:
            if "skills" in row:
                row["skills"] = _tidy(row["skills"])
        setattr(profile, name, [table(position=place, **row) for place, row in enumerate(rows)])
    for name, value in data.items():
        setattr(profile, name, value)
    profile.skills = _tidy(body.skills)
    profile.updated_at = now()
    session.commit()
    return profile


def _tidy(skills: list) -> list:
    return list(dict.fromkeys(canonical(skill) for skill in skills))


@router.get("/skills/gaps", response_model=SkillGaps)
def skill_gaps(session: SessionDep, matcher: MatcherDep):
    """What to learn next, counted from the jobs that already suit you."""
    return gaps.find_gaps(session, matcher)


@router.get("/ai/status", response_model=AIStatus)
def ai_status():
    """Which model would be used, and what to do if there is none. Asks only the model's own server."""
    return providers.current().status()


@router.get("/settings", response_model=SettingsOut)
def read_settings(register: RegisterDep, database: DatabaseDep):
    """What is configured. Keys are never returned, only whether they are present."""
    loaded = register.load()
    return {
        "sources": [{"name": name, "ready": discovery.has_key(name), "needs": KEYS.get(name, [])} for name in discovery.SOURCES],
        "register_downloaded_at": register.downloaded_at(),
        "register_employers": len(set(loaded.by_name.values())) if loaded else None,
        "follow_up_days": load_settings().follow_up_days, "database": str(database.path),
    }


@router.get("/sponsors/check", response_model=EmployerCheck)
def check_employer(company: Annotated[str, Query(min_length=2, max_length=200)], register: RegisterDep):
    problem = register.refresh()
    loaded = register.load()
    if not loaded:
        raise HTTPException(503, problem or "The sponsor register is not available")
    status, names = loaded.check(company)
    return {"company": company, "licence": status, "label": REGISTER[status], "names": names, "problem": problem}
