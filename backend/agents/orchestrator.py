"""Running workflows one at a time, in the background.

Everything about a run is in the database: which steps are done, what they produced,
and what is waiting for an answer. So a run survives a restart, a failed run can go
on from the step that failed, and a question can wait for days.
"""

from __future__ import annotations

import contextlib
import logging
import threading

from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from jobhunt_core.storage import now

from ..ai import providers
from ..db import Database
from ..models import AgentRun, AgentStep, Approval, FollowUp, Job
from ..services import applications
from ..services.sponsorship import RegisterFile
from .agents import AGENTS
from .tools import CannotContinue, Cancelled, Context, RetryLater, Toolbox
from .workflows import WORKFLOWS, Step

log = logging.getLogger("jobhunt.agents")
ATTEMPTS = 3
MAX_RESTARTS = 2  # a run that keeps stopping the server must not be started for ever
FINISHED = ("succeeded", "partial", "failed", "cancelled")


class NotPossible(Exception):
    """The request does not fit the state of the run. The message is for the person who asked."""


class Orchestrator:
    def __init__(self, database: Database, register: RegisterFile, delays: tuple = (3, 15)):
        self.database, self.register, self.delays = database, register, delays
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None
        self._deciding = threading.Lock()

    # --- asking for work

    def queue(self, session: Session, workflow: str, task: dict, trigger: str = "manual", title: str = "", schedule_id: int | None = None) -> AgentRun:
        """Add a run. The caller gets it back at once, and the worker does it as soon as it is free."""
        if session.scalar(select(AgentRun.id).where(AgentRun.workflow == workflow, AgentRun.input == task, AgentRun.status.in_(["queued", "running"])).limit(1)):
            raise NotPossible("This is already running or waiting for its turn")
        run = AgentRun(workflow=workflow, title=title or WORKFLOWS[workflow].title, trigger=trigger, schedule_id=schedule_id, job_uid=task.get("uid"),
                       status="queued", input=task, state={}, created_at=now())
        session.add(run)
        session.commit()
        self._wake.set()
        return run

    def cancel(self, session: Session, run: AgentRun) -> None:
        if run.status in FINISHED:
            raise NotPossible("This has already finished")
        if run.status == "running":
            run.status = "cancelling"  # the worker notices before its next tool call
        else:
            self._finish(session, run, "cancelled", "Stopped by you.")
        session.commit()

    def retry(self, session: Session, run: AgentRun) -> None:
        """Go on from the first step that had a problem. Later steps are done again too, because they built on it."""
        if run.status not in ("failed", "partial", "cancelled"):
            raise NotPossible("Only a run that stopped or had problems can be tried again")
        kept = {name: value for name, value in run.state.items() if name.endswith(":allowed")}
        for step in WORKFLOWS[run.workflow].steps:
            output = run.state.get(step.name)
            if output is None or "failed" in output or output.get("problems"):
                break
            kept[step.name] = output
        run.state = kept
        run.status, run.finished_at, run.summary, run.restarts = "queued", None, "", 0
        session.commit()
        self._wake.set()

    def decide(self, session: Session, approval_id: int, yes: bool, prepare: bool = False, use_ai: bool = False) -> Approval:
        """Carry out a person's answer. This is the only place where an agent's idea changes an application."""
        with self._deciding:
            approval = session.get(Approval, approval_id, populate_existing=True)
            if not approval:
                raise LookupError
            if approval.status != "pending":
                raise NotPossible("This was already answered")
            job = session.get(Job, approval.job_uid) if approval.job_uid else None
            approval.status, approval.decided_at = "approved" if yes else "rejected", now()
            if approval.kind == "continue":
                self._go_on(session, approval, yes)
            elif yes and approval.kind == "shortlist":
                if job.status != "new":
                    approval.status = "expired"
                else:
                    applications.set_stage(session, job, "shortlisted")
                    applications.record(session, job.uid, "Shortlisted from an agent's suggestion")
            elif yes and approval.kind == "follow_up":
                if job.status != applications.WAITING:
                    approval.status = "expired"
                else:
                    session.add(FollowUp(job_uid=job.uid, due_on=approval.details["due_on"], note=approval.details["note"], created_at=now()))
                    applications.record(session, job.uid, f"Follow-up planned for {approval.details['due_on']}: {approval.details['note']}")
            elif yes and approval.kind == "interview" and job.status != "interview":
                approval.status = "expired"
            session.commit()
            if approval.status == "approved" and approval.kind == "interview":
                with contextlib.suppress(NotPossible):
                    self.queue(session, "interview", {"uid": job.uid, "use_ai": use_ai}, "approval", f"Practice interview for {job.title}"[:200])
            if approval.status == "approved" and approval.kind == "shortlist" and prepare:
                with contextlib.suppress(NotPossible):  # it is already being prepared
                    self.prepare(session, job, use_ai, trigger="approval")
        self._wake.set()
        return approval

    def prepare(self, session: Session, job: Job, use_ai: bool, trigger: str = "manual") -> AgentRun:
        return self.queue(session, "prepare", {"uid": job.uid, "use_ai": use_ai}, trigger, f"Prepare {job.title}{f' at {job.company}' if job.company else ''}"[:200])

    def _go_on(self, session: Session, approval: Approval, yes: bool) -> None:
        run = session.get(AgentRun, approval.run_id)
        if run.status != "waiting":
            approval.status = "expired"
        elif yes:
            run.state = {**run.state, f"{approval.details['step']}:allowed": True}
            run.status = "queued"
        else:
            self._finish(session, run, "cancelled", "You chose not to go on.")

    # --- doing the work

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="agents", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if self.work_once():
                    continue
            except Exception:  # the worker must outlive any single failure
                log.exception("the agent worker had an unexpected problem")
            self._wake.wait(5)
            self._wake.clear()

    def recover(self) -> None:
        """At start-up, put back the runs that were cut off when the server stopped."""
        with self.database.session() as session:
            for run in session.scalars(select(AgentRun).where(AgentRun.status.in_(["running", "cancelling"]))):
                for step in run.steps:
                    if step.status == "running":
                        step.status, step.error, step.finished_at = "failed", "The server stopped during this step", now()
                if run.status == "cancelling":
                    self._finish(session, run, "cancelled", "Stopped by you.")
                elif run.restarts >= MAX_RESTARTS:
                    self._finish(session, run, "failed", "The server stopped several times during this run, so it was not started again.")
                else:
                    run.status, run.restarts = "queued", run.restarts + 1
            session.commit()

    def work_once(self) -> bool:
        """Do the oldest waiting run. Returns False when there is nothing to do."""
        with self.database.session() as session:
            run_id = session.scalar(select(AgentRun.id).where(AgentRun.status == "queued").order_by(AgentRun.id).limit(1))
            if not run_id:
                return False
            claimed = session.execute(update(AgentRun).where(AgentRun.id == run_id, AgentRun.status == "queued").values(status="running", started_at=now()))
            session.commit()
            if claimed.rowcount:
                self._run(session, session.get(AgentRun, run_id, populate_existing=True))
            return True

    def _run(self, session: Session, run: AgentRun) -> None:
        workflow = WORKFLOWS[run.workflow]
        try:
            for step in workflow.steps:
                if step.name in run.state:
                    continue
                if self._must_ask(session, run, step):
                    return
                output, error = self._do(session, run, step)
                if error and step.required:
                    self._finish(session, run, "failed", error)
                    session.commit()
                    return
                run.state = {**run.state, step.name: {"failed": error} if error else output}
                session.commit()
            troubled = any(isinstance(output, dict) and ("failed" in output or output.get("problems")) for output in run.state.values())
            self._finish(session, run, "partial" if troubled else "succeeded", workflow.summary(run))
        except Cancelled:
            self._finish(session, run, "cancelled", "Stopped by you.")
        session.commit()

    def _must_ask(self, session: Session, run: AgentRun, step: Step) -> bool:
        """Stop and wait if this step needs a person's answer first."""
        reason = step.question(run) if step.question and f"{step.name}:allowed" not in run.state else ""
        if not reason:
            return False
        session.add(Approval(run_id=run.id, kind="continue", job_uid=run.job_uid, title=f"{run.title}: go on anyway?", reason=reason, details={"step": step.name},
                             status="pending", created_at=now()))
        run.status = "waiting"
        session.commit()
        return True

    def _do(self, session: Session, run: AgentRun, step: Step) -> tuple:
        """Let one agent work, with retries. Returns (output, error), and one of them is empty."""
        agent = AGENTS[step.agent]
        record = AgentStep(run_id=run.id, name=step.name, agent=agent.name, status="running", input={}, log=[], started_at=now())
        session.add(record)
        session.commit()
        context = Context(session, self.database, self.register, run, record)
        error = ""
        try:
            task = agent.Input.model_validate(step.task(run))
            record.input = task.model_dump()
            if {"review_with_ai", "draft_document", "create_practice"} & set(agent.tools) and (record.input.get("ai_reviews") or record.input.get("use_ai")):
                model = providers.current()
                context.model = model if model.status().ready else None
            for attempt in range(1, ATTEMPTS + 1):
                record.attempts = attempt
                try:
                    context.stop_if_cancelled()
                    output = agent.Output.model_validate(agent.work(Toolbox(context, agent.tools), task, context)).model_dump()
                    record.status, record.output, record.finished_at = "succeeded", output, now()
                    session.commit()
                    return output, ""
                except (RetryLater, OperationalError) as problem:
                    session.rollback()
                    error = str(problem) if isinstance(problem, RetryLater) else "The database was busy"
                    if attempt < ATTEMPTS:
                        context.log(f"Attempt {attempt} did not work: {error}. Trying again")
                        self._pause(self.delays[min(attempt, len(self.delays)) - 1])
        except Cancelled:
            session.rollback()
            record.status, record.error, record.finished_at = "failed", "Stopped by you", now()
            session.commit()
            raise
        except CannotContinue as problem:
            session.rollback()
            error = str(problem)
        except Exception as problem:  # an agent's mistake must not stop the worker
            session.rollback()
            log.exception("agent %s failed in run %s", agent.name, run.id)
            error = f"Unexpected problem ({type(problem).__name__}). The server log has the details"
        record.status, record.error, record.finished_at = "failed", error, now()
        session.commit()
        return None, error

    def _pause(self, seconds: float) -> None:
        if seconds:
            self._stop.wait(seconds)

    @staticmethod
    def _finish(session: Session, run: AgentRun, status: str, summary: str) -> None:
        run.status, run.summary, run.finished_at = status, summary, now()
        for approval in session.scalars(select(Approval).where(Approval.run_id == run.id, Approval.kind == "continue", Approval.status == "pending")):
            approval.status, approval.decided_at = "expired", now()
