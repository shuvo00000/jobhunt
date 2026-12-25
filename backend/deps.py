"""Things every route needs."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import Database
from .models import CandidateProfile, Job, OWNER
from .services import similarity
from .services.matching import Matcher
from .agents.orchestrator import Orchestrator
from .services.sponsorship import RegisterFile


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.database.session() as session:
        yield session


def get_database(request: Request) -> Database:
    return request.app.state.database


def get_files(request: Request) -> Path:
    """Where uploads are kept: next to the database, so they move together."""
    return request.app.state.database.path.parent / "data" / "documents"


def get_register(request: Request) -> RegisterFile:
    return request.app.state.register


SessionDep = Annotated[Session, Depends(get_session)]
DatabaseDep = Annotated[Database, Depends(get_database)]
def get_orchestrator(request: Request) -> Orchestrator:
    return request.app.state.orchestrator


OrchestratorDep = Annotated[Orchestrator, Depends(get_orchestrator)]
FilesDep = Annotated[Path, Depends(get_files)]
RegisterDep = Annotated[RegisterFile, Depends(get_register)]


def get_job(uid: str, session: SessionDep) -> Job:
    job = session.get(Job, uid)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


def get_profile(session: SessionDep) -> CandidateProfile | None:
    return session.get(CandidateProfile, OWNER)


JobDep = Annotated[Job, Depends(get_job)]
ProfileDep = Annotated[CandidateProfile | None, Depends(get_profile)]


def get_matcher(session: SessionDep, profile: ProfileDep) -> Matcher:
    return Matcher(profile, similarity.ranks(session, profile) if profile else None)


MatcherDep = Annotated[Matcher, Depends(get_matcher)]
