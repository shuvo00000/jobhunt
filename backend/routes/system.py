"""First-time setup, backups, and what went wrong."""

from __future__ import annotations

import platform
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from .. import VERSION
from ..ai import providers
from ..deps import DatabaseDep, MatcherDep, SessionDep
from ..models import Job, JobSearch, Schedule, Setting
from ..schemas import Backup, CompanyBoard, Diagnostics, ErrorIn, HiddenSetupIn, Setup
from ..services import backup, discovery
from ..services.company_boards import COMPANIES

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/setup", response_model=Setup)
def get_setup(session: SessionDep, matcher: MatcherDep):
    """What is left to do before JobHunt is useful, worked out from what is there."""
    profile = matcher.profile
    sources = any(discovery.usable_sources(search) for search in session.scalars(select(JobSearch)))
    steps = [
        ("profile", "Tell JobHunt about you", "Upload your CV, or add your skills and projects yourself.", "/documents", matcher.ready, False),
        ("goals", "Say what you are looking for", "Target job titles, places, and whether you need sponsorship.", "/profile", bool(profile and profile.target_titles), False),
        ("sources", "Choose where to look", "Pick companies, or connect Adzuna and Reed.", "/jobs", sources, False),
        ("search", "Find your first jobs", "It checks sponsorship and scores each job against your profile.", "/jobs", bool(session.scalar(select(Job.uid).where(Job.source != "manual").limit(1))), False),
        ("automation", "Let it search by itself", "Switch on the morning search, and answer its suggestions.", "/automation", bool(session.scalar(select(Schedule.id).where(Schedule.enabled).limit(1))), True),
        ("ai", "Add an AI model", "Free with Ollama. It writes reviews and improves the wording of drafts.", "/settings", providers.current().status().ready, True),
    ]
    hidden = session.get(Setting, "setup")
    return {"steps": [dict(zip(("key", "title", "text", "link", "done", "optional"), step, strict=True)) for step in steps],
            "finished": all(done or optional for *_, done, optional in steps), "hidden": bool(hidden and hidden.value.get("hidden"))}


@router.put("/setup", response_model=Setup)
def hide_setup(body: HiddenSetupIn, session: SessionDep, matcher: MatcherDep):
    session.merge(Setting(key="setup", value={"hidden": body.hidden}))
    session.commit()
    return get_setup(session, matcher)


@router.get("/companies", response_model=list[CompanyBoard])
def suggested_companies():
    """Boards that can be searched without a key."""
    return [{"name": name, "source": source, "board": board, "about": about} for name, source, board, about in COMPANIES]


@router.get("/backups", response_model=list[Backup])
def list_backups(database: DatabaseDep):
    return backup.listed(database)


@router.post("/backups", response_model=Backup, status_code=201)
def make_backup(database: DatabaseDep):
    path = backup.create(database)
    return next(item for item in backup.listed(database) if item["name"] == path.name)


@router.get("/backups/{name}")
def download_backup(name: str, database: DatabaseDep):
    return FileResponse(_backup(database, name), media_type="application/zip", filename=name)


@router.delete("/backups/{name}", status_code=204)
def delete_backup(name: str, database: DatabaseDep):
    _backup(database, name).unlink()
    return Response(status_code=204)


@router.get("/diagnostics", response_model=Diagnostics)
def diagnostics(request: Request, session: SessionDep, database: DatabaseDep):
    """What a bug report needs. It has no personal data and no keys."""
    return {"version": VERSION, "python": platform.python_version(), "system": f"{platform.system()} {platform.release()}",
            "database_mb": round(database.path.stat().st_size / 1_048_576, 1), "jobs": session.scalar(select(func.count()).select_from(Job)), "errors": request.app.state.errors.recent()}


@router.post("/diagnostics/errors", status_code=204)
def report_error(body: ErrorIn, request: Request):
    """The interface reports its own errors here. They stay on this computer."""
    request.app.state.errors.add(f"browser {body.where}", body.message, body.detail)
    return Response(status_code=204)


@router.delete("/diagnostics/errors", status_code=204)
def clear_errors(request: Request):
    request.app.state.errors.clear()
    return Response(status_code=204)


def _backup(database, name: str) -> Path:
    path = backup.folder(database) / name
    if not backup.NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(404, "Backup not found")
    return path
