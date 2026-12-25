"""Agents, their runs, the questions they ask, and schedules."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import scheduler
from ..agents.agents import AGENTS
from ..agents.orchestrator import NotPossible
from ..agents.tools import TOOLS
from ..deps import JobDep, MatcherDep, OrchestratorDep, SessionDep
from ..models import AgentRun, Approval, JobSearch, Schedule
from ..schemas import (AgentInfo, AgentRunDetail, AgentRunSummary, ApprovalOut, Automation, DecisionIn, PausedIn, PrepareIn, ScheduleIn,
                       ScheduleOptions, ScheduleOut)

router = APIRouter(prefix="/api", tags=["automation"])


def first_schedule(session: Session) -> Schedule:
    """An example to switch on. It starts switched off, so nothing runs that you did not ask for."""
    return Schedule(name="Morning search", workflow="daily", search_id=session.scalar(select(JobSearch.id).order_by(JobSearch.id).limit(1)), repeat="weekdays",
                    at="08:00", every_hours=6, options=ScheduleOptions(ai_reviews=3).model_dump(), enabled=False)


@router.get("/agents", response_model=list[AgentInfo])
def list_agents():
    return [{"name": agent.name, "title": agent.title, "responsibility": agent.responsibility, "asks_first": agent.asks_first,
             "tools": [TOOLS[name].__doc__ for name in agent.tools]} for agent in AGENTS.values()]


@router.get("/agents/executions", response_model=list[AgentRunSummary])
def list_runs(session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return session.scalars(select(AgentRun).order_by(AgentRun.id.desc()).limit(limit)).all()


@router.get("/agents/executions/{run_id}", response_model=AgentRunDetail)
def get_run(run_id: int, session: SessionDep):
    return _detail(_find(session, run_id))


@router.post("/agents/executions/{run_id}/cancel", response_model=AgentRunDetail)
def cancel_run(run_id: int, session: SessionDep, orchestrator: OrchestratorDep):
    run = _find(session, run_id)
    _try(lambda: orchestrator.cancel(session, run))
    return _detail(run)


@router.post("/agents/executions/{run_id}/retry", response_model=AgentRunDetail)
def retry_run(run_id: int, session: SessionDep, orchestrator: OrchestratorDep):
    run = _find(session, run_id)
    _try(lambda: orchestrator.retry(session, run))
    return _detail(run)


@router.get("/approvals", response_model=list[ApprovalOut])
def list_approvals(session: SessionDep, status: Literal["pending", "all"] = "pending"):
    query = select(Approval).order_by(Approval.run_id.desc(), Approval.id).limit(100)  # agents ask about the best one first
    return session.scalars(query.where(Approval.status == "pending") if status == "pending" else query).all()


@router.post("/approvals/{approval_id}", response_model=ApprovalOut)
def decide(approval_id: int, body: DecisionIn, session: SessionDep, orchestrator: OrchestratorDep):
    """Answer an agent. "expired" in the reply means that the job had moved on, so nothing was changed."""
    try:
        return _try(lambda: orchestrator.decide(session, approval_id, body.approve, body.prepare, body.use_ai))
    except LookupError:
        raise HTTPException(404, "This question no longer exists") from None


@router.post("/jobs/{uid}/prepare", response_model=AgentRunSummary, status_code=202)
def prepare(body: PrepareIn, job: JobDep, session: SessionDep, matcher: MatcherDep, orchestrator: OrchestratorDep):
    """Let the agents check this job and draft a CV and a letter, in the background."""
    if not matcher.ready:
        raise HTTPException(400, "Fill in your profile first. Documents are written from it and from nothing else.")
    return _try(lambda: orchestrator.prepare(session, job, body.use_ai))


@router.get("/automation", response_model=Automation)
def get_automation(session: SessionDep):
    return {"paused": scheduler.is_paused(session), "schedules": session.scalars(select(Schedule).order_by(Schedule.id)).all()}


@router.put("/automation", response_model=Automation)
def pause_automation(body: PausedIn, session: SessionDep):
    """Pause or go on with every schedule. What is running now is not stopped, and missed times are not made up."""
    if not body.paused and scheduler.is_paused(session):
        for schedule in session.scalars(select(Schedule).where(Schedule.enabled)):
            schedule.next_run_at = scheduler.next_time(schedule)
    scheduler.set_paused(session, body.paused)
    session.commit()
    return get_automation(session)


@router.post("/automation/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(body: ScheduleIn, session: SessionDep):
    schedule = Schedule()
    session.add(schedule)
    return _save(session, schedule, body)


@router.put("/automation/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(schedule_id: int, body: ScheduleIn, session: SessionDep):
    return _save(session, _schedule(session, schedule_id), body)


@router.delete("/automation/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: int, session: SessionDep):
    session.delete(_schedule(session, schedule_id))
    session.commit()
    return Response(status_code=204)


@router.post("/automation/schedules/{schedule_id}/run", response_model=AgentRunSummary, status_code=202)
def run_now(schedule_id: int, session: SessionDep, orchestrator: OrchestratorDep):
    """Do what this schedule does, once, now. It works while automation is paused, because you asked for it."""
    schedule = _schedule(session, schedule_id)
    return _try(lambda: orchestrator.queue(session, schedule.workflow, scheduler.task_for(schedule), "manual", schedule.name, schedule.id))


def _save(session: Session, schedule: Schedule, body: ScheduleIn) -> Schedule:
    if body.workflow == "daily" and not (body.search_id and session.get(JobSearch, body.search_id)):
        raise HTTPException(422, "Choose which saved search to run")
    for name, value in body.model_dump().items():
        setattr(schedule, name, value)
    schedule.next_run_at = scheduler.next_time(schedule) if schedule.enabled else None
    session.commit()
    return schedule


def _schedule(session: Session, schedule_id: int) -> Schedule:
    schedule = session.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(404, "Schedule not found")
    return schedule


def _find(session: Session, run_id: int) -> AgentRun:
    run = session.get(AgentRun, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


def _detail(run: AgentRun) -> dict:
    outputs = [output for output in run.state.values() if isinstance(output, dict)]
    return {**{name: getattr(run, name) for name in AgentRunSummary.model_fields}, "steps": run.steps,
            "problems": [text for output in outputs for text in ([output["failed"]] if "failed" in output else output.get("problems", []))],
            "practice_id": next((output["session_id"] for output in outputs if "session_id" in output), None),
            "documents": [number for output in outputs for number in output.get("documents", [])]}


def _try(work):
    try:
        return work()
    except NotPossible as error:
        raise HTTPException(409, str(error)) from None
