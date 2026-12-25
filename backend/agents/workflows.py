"""Which agents run, in which order, and where a person has to decide first."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..models import AgentRun


@dataclass(frozen=True)
class Step:
    name: str  # its output is kept in run.state under this name
    agent: str
    task: Callable[[AgentRun], dict]  # builds the agent's input from the run
    required: bool = True  # when False, the run goes on if this step fails
    question: Callable[[AgentRun], str] | None = None  # a reason to ask before this step, or an empty string


@dataclass(frozen=True)
class Workflow:
    name: str
    title: str
    description: str
    steps: tuple
    summary: Callable[[AgentRun], str]
    schedulable: bool = True


def _of(run: AgentRun, step: str) -> dict:
    """What a step produced. Empty if it has not run or did not work."""
    result = run.state.get(step) or {}
    return {} if "failed" in result else result


def _count(number: int, one: str, many: str = "") -> str:
    return f"{number} {one if number == 1 else many or one + 's'}"


def _daily_summary(run: AgentRun) -> str:
    found, analysed, managed = _of(run, "discover"), _of(run, "analyse"), _of(run, "manage")
    return ". ".join([
        f"{_count(found.get('added', 0), 'new job')} from {found.get('found', 0)} found", _count(len(analysed.get("suggested", [])), "suggestion"),
        _count(managed.get("asked", 0), "follow-up to consider", "follow-ups to consider")]) + "."


WORKFLOWS = {workflow.name: workflow for workflow in (
    Workflow("daily", "Search and suggest", "Searches the job boards, checks sponsorship, scores everything you have not reviewed, and looks after your applications.", (
        Step("discover", "discovery", lambda run: {"search_id": run.input["search_id"]}),
        Step("sponsorship", "sponsorship", lambda run: {"uids": _of(run, "discover").get("new_uids", [])[:60]}, required=False),
        Step("analyse", "analysis", lambda run: {name: run.input[name] for name in ("suggest", "min_score", "min_salary", "ai_reviews") if name in run.input}, required=False),
        Step("manage", "management", lambda run: {}, required=False),
    ), _daily_summary),
    Workflow("follow_ups", "Check applications", "Looks for applications without a reply and dates that are coming up.", (
        Step("manage", "management", lambda run: {}),
    ), lambda run: f"{_count(_of(run, 'manage').get('silent', 0), 'application')} without a reply. {_count(_of(run, 'manage').get('asked', 0), 'follow-up to consider', 'follow-ups to consider')}."),
    Workflow("prepare", "Prepare an application", "Checks one job again, asks you if something speaks against it, then drafts a CV and a cover letter.", (
        Step("sponsorship", "sponsorship", lambda run: {"uids": [run.input["uid"]]}, required=False),
        Step("analyse", "analysis", lambda run: {"uids": [run.input["uid"]], "suggest": 0}),
        Step("write", "preparation", lambda run: {"uid": run.input["uid"], "use_ai": run.input.get("use_ai", False)},
             question=lambda run: " ".join(_of(run, "analyse").get("concerns", []))),
    ), lambda run: f"{_count(len(_of(run, 'write').get('documents', [])), 'draft')} ready for you to check.", schedulable=False),
    Workflow("interview", "Prepare for an interview", "Makes a practice interview for one job.", (
        Step("practice", "interview", lambda run: {"uid": run.input["uid"], "use_ai": run.input.get("use_ai", False)}),
    ), lambda run: "Your practice interview is ready.", schedulable=False),
    Workflow("strategy", "Weekly review", "Looks at your outcomes, practice and skill gaps, and sets priorities.", (
        Step("review", "strategy", lambda run: {}),
    ), lambda run: "First: " + _of(run, "review")["priorities"][0]["title"] + "." if _of(run, "review").get("priorities") else "Nothing is pressing this week."),
)}
