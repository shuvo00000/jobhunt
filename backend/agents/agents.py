"""The agents. Each has one responsibility, its own tools, and a fixed input and output."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, Field

from .tools import CannotContinue, Context, RetryLater, Toolbox


@dataclass(frozen=True)
class Agent:
    name: str
    title: str
    responsibility: str
    asks_first: str  # what needs a person's approval, or an empty string
    tools: tuple
    Input: type[BaseModel]
    Output: type[BaseModel]
    work: Callable[[Toolbox, BaseModel, Context], BaseModel]


def _at(company: str) -> str:
    return f" at {company}" if company else ""


class Output(BaseModel):
    problems: list[str] = []  # things that went wrong without stopping the work


# --- 1. discovery

class DiscoveryIn(BaseModel):
    search_id: int | None  # None when the search was deleted after it was scheduled


class DiscoveryOut(Output):
    found: int
    added: int
    hidden: int
    updated: int
    new_uids: list[str]


def _discover(tools: Toolbox, task: DiscoveryIn, _ctx: Context) -> DiscoveryOut:
    return DiscoveryOut(**tools.search_boards(task.search_id))


# --- 2. sponsorship

class SponsorshipIn(BaseModel):
    uids: list[str]


class SponsorshipOut(Output):
    checked: int = 0
    offered: int = 0
    refused: int = 0
    unclear: int = 0
    licensed: int = 0


def _sponsorship(tools: Toolbox, task: SponsorshipIn, ctx: Context) -> SponsorshipOut:
    result, problems = SponsorshipOut(), []
    for uid in task.uids:
        found = tools.check_sponsorship(uid)
        result.checked += 1
        result.offered += found["status"] == "offers"
        result.refused += found["status"] == "refuses"
        result.unclear += found["status"] not in {"offers", "refuses"}
        result.licensed += found["licence"] == "licensed"
        problems += found["problems"]
    result.problems = list(dict.fromkeys(problems))
    ctx.log(f"{result.checked} checked: {result.offered} offer sponsorship, {result.refused} refuse it, {result.unclear} unclear. {result.licensed} employers are licensed")
    return result


# --- 3. analysis

class AnalysisIn(BaseModel):
    uids: list[str] | None = None  # None means every job not reviewed yet
    suggest: int = Field(default=5, ge=0, le=20)
    min_score: int = Field(default=60, ge=0, le=100)
    min_salary: int | None = None
    ai_reviews: int = Field(default=0, ge=0, le=10)


class Suggestion(BaseModel):
    uid: str
    title: str
    company: str
    score: int
    why: str


class AnalysisOut(Output):
    analysed: int = 0
    suggested: list[Suggestion] = []
    concerns: list[str] = []
    reviewed: int = 0


def _analyse(tools: Toolbox, task: AnalysisIn, ctx: Context) -> AnalysisOut:
    if not ctx.matcher.ready:
        raise CannotContinue("Your profile has no skills yet, so there is nothing to compare jobs with")
    result, suitable, low_pay = AnalysisOut(), [], 0
    for uid in task.uids if task.uids is not None else tools.unreviewed_jobs():
        found = tools.score_job(uid)
        result.analysed += 1
        if task.uids is not None:
            result.concerns += found["blockers"]
        if found["score"] is None or found["score"] < task.min_score or found["blockers"]:
            continue
        if task.min_salary and found["salary_max"] and found["salary_max"] < task.min_salary:
            low_pay += 1
            continue
        suitable.append(Suggestion(uid=uid, **{name: found[name] for name in ("title", "company", "score", "why")}))
    suitable.sort(key=lambda item: -item.score)
    ctx.log(f"{result.analysed} scored, {len(suitable)} suitable" + (f", {low_pay} left out for pay below your minimum" if low_pay else ""))
    reviewed = set()
    if task.ai_reviews and ctx.model is None:
        ctx.log("No AI model is available, so there are no written reviews this time")
    for item in suitable[:task.ai_reviews if ctx.model else 0]:
        try:
            reviewed.add(tools.review_with_ai(item.uid) and item.uid)
        except (CannotContinue, RetryLater) as error:  # a review is a nicety, so carry on without it
            result.problems.append(f"AI review: {error}")
            break
    result.reviewed = len(reviewed)
    for item in suitable[:task.suggest]:
        note = " It has an AI review." if item.uid in reviewed else ""
        if tools.propose("shortlist", item.uid, f"Shortlist {item.title}{_at(item.company)}", f"{item.score}% match. {item.why}{note}", {"score": item.score}):
            result.suggested.append(item)
    return result


# --- 4. preparation

class PreparationIn(BaseModel):
    uid: str
    use_ai: bool = False


class PreparationOut(Output):
    documents: list[int]


def _prepare(tools: Toolbox, task: PreparationIn, ctx: Context) -> PreparationOut:
    if not ctx.matcher.ready:
        raise CannotContinue("Your profile has no skills yet, and documents are written from it")
    documents, problems = [], []
    for kind in ("cv", "letter"):
        try:
            documents.append(tools.draft_document(task.uid, kind, task.use_ai and ctx.model is not None))
        except RetryLater as error:
            if not task.use_ai:
                raise
            problems.append(f"The model could not write this, so your own words were used: {error}")
            documents.append(tools.draft_document(task.uid, kind, False))
    if task.use_ai and ctx.model is None:
        problems.append("No AI model was available, so your own words were used")
    return PreparationOut(documents=documents, problems=problems)


# --- 5. application management

class ManagementIn(BaseModel):
    pass


class ManagementOut(Output):
    silent: int = 0
    asked: int = 0
    soon: list[str] = []


def _manage(tools: Toolbox, _task: ManagementIn, ctx: Context) -> ManagementOut:
    dates, result = tools.application_dates(), ManagementOut()
    planned = {item["uid"] for item in (*dates["attention"], *dates["upcoming"]) if item["kind"] == "follow-up"}
    for item in dates["attention"]:
        if item["kind"] != "no reply":
            result.soon.append(f"{item['title']}: {item['text']}, {item['date'][:10]} (overdue)")
            continue
        result.silent += 1
        if item["uid"] not in planned:
            note = f"Ask {item['company'] or 'the employer'} for news about your application"
            result.asked += tools.propose("follow_up", item["uid"], f"Plan a follow-up for {item['title']}{_at(item['company'])}", f"{item['text']}.",
                                          {"due_on": date.today().isoformat(), "note": note[:200]})
    for item in tools.interviews_without_practice():
        result.asked += tools.propose("interview", item["uid"], f"Practise for your interview: {item['title']}{_at(item['company'])}",
                                      "You are at the interview stage and have not practised for this job yet.", {})
    result.soon += [f"{item['title']}: {item['text']}, {item['date'][:10]}" for item in dates["upcoming"][:10]]
    ctx.log(f"{result.silent} without a reply, {len(result.soon)} other dates to know about")
    return result


# --- 6. interviews

class InterviewIn(BaseModel):
    uid: str
    use_ai: bool = False


class InterviewOut(Output):
    session_id: int


def _interview(tools: Toolbox, task: InterviewIn, ctx: Context) -> InterviewOut:
    if not ctx.matcher.ready:
        raise CannotContinue("Your profile has no skills yet, and the questions are chosen from it")
    try:
        return InterviewOut(session_id=tools.create_practice(task.uid, task.use_ai and ctx.model is not None))
    except RetryLater as error:
        if not task.use_ai:
            raise
        return InterviewOut(session_id=tools.create_practice(task.uid, False), problems=[f"The model added no questions: {error}"])


# --- 7. strategy

class StrategyIn(BaseModel):
    pass


class StrategyOut(Output):
    applications: int = 0
    interviews: int = 0
    priorities: list[dict] = []


def _strategy(tools: Toolbox, _task: StrategyIn, ctx: Context) -> StrategyOut:
    counted, missing, priorities = tools.read_outcomes(), tools.read_gaps(), tools.set_priorities()
    results = counted["outcomes"]
    ctx.log(f"{results['applications']} applications, {results['replies']} replies, {results['interviews']} interviews, {results['offers']} offers")
    if missing:
        ctx.log(f"Most wanted skills that you lack: {', '.join(item['skill'] for item in missing[:3])}")
    for item in priorities:
        ctx.log(f"{item['title']}. {item['reason']}")
    return StrategyOut(applications=results["applications"], interviews=results["interviews"], priorities=priorities)


AGENTS = {agent.name: agent for agent in (
    Agent("discovery", "Job Discovery Agent", "Runs your saved searches, tidies what comes back, removes duplicates and stores what is new.", "",
          ("search_boards",), DiscoveryIn, DiscoveryOut, _discover),
    Agent("sponsorship", "Sponsorship Intelligence Agent", "Reads what each advert says about sponsorship and checks the employer on the Home Office register.", "",
          ("check_sponsorship",), SponsorshipIn, SponsorshipOut, _sponsorship),
    Agent("analysis", "Job Analysis Agent", "Scores jobs against your profile, writes AI reviews of the best ones and suggests which to shortlist.", "Shortlisting a job",
          ("unreviewed_jobs", "score_job", "review_with_ai", "propose"), AnalysisIn, AnalysisOut, _analyse),
    Agent("preparation", "Application Preparation Agent", "Drafts a CV and a cover letter for one job, using only what is in your profile.", "Every document stays a draft until you approve it",
          ("draft_document",), PreparationIn, PreparationOut, _prepare),
    Agent("management", "Application Management Agent", "Watches your applications for silence, deadlines and interviews, and suggests follow-ups.", "Planning a follow-up or a practice interview",
          ("application_dates", "interviews_without_practice", "propose"), ManagementIn, ManagementOut, _manage),
    Agent("interview", "Interview Preparation Agent", "Makes a practice interview for one job from its advert and your profile.", "",
          ("create_practice",), InterviewIn, InterviewOut, _interview),
    Agent("strategy", "Job Search Strategy Agent", "Looks at how your applications and practice went, and sets priorities for the week.", "",
          ("read_outcomes", "read_gaps", "set_priorities"), StrategyIn, StrategyOut, _strategy),
)}
