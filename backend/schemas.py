"""What the API accepts and returns."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from .services.discovery import SOURCES
from .services.files import clean

Stage = Literal["shortlisted", "preparing", "applied", "assessment", "interview", "offer", "rejected", "withdrawn"]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OptionalLine = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Lines = Annotated[list[Line], Field(max_length=100), AfterValidator(lambda items: list(dict.fromkeys(items)))]
# A company's name on Greenhouse or Lever becomes part of a web address.
Board = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9._-]{1,100}$")]
Boards = Annotated[list[Board], Field(max_length=50), AfterValidator(lambda items: list(dict.fromkeys(items)))]


def web_address(value: str) -> str:
    if value and not re.match(r"https?://", value, re.I):
        raise ValueError("must start with http:// or https://")
    return value


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MatchSummary(BaseModel):
    score: int | None
    coverage: int
    why: str


class JobSummary(BaseModel):
    uid: str
    source: str
    title: str
    company: str
    location: str
    url: str
    posted: str
    closes: str
    salary: str
    status: str
    saved: bool
    first_seen: str
    level: str
    work_mode: str
    employment_type: str
    sponsorship: str
    licence: str
    full_text: bool
    hidden_reason: str
    match: MatchSummary | None


class JobPage(BaseModel):
    items: list[JobSummary]
    total: int
    page: int
    page_size: int


class MatchPart(BaseModel):
    key: str
    label: str
    weight: int
    score: int | None
    detail: str


class SkillJudgement(BaseModel):
    skills: list[str]  # more than one means that any of them will do
    matched: list[str]
    level: Literal["required", "optional", "mentioned"]
    status: Literal["have", "related", "missing"]
    evidence: list[str]
    sentence: str


class Match(MatchSummary):
    blockers: list[str]
    parts: list[MatchPart]
    skills: list[SkillJudgement]
    separated: bool
    partial_text: bool


class Asks(BaseModel):
    duties: list[str]
    soft_skills: list[str]
    education: str
    graduation: str


class ReviewStrength(BaseModel):
    point: str
    advert_quote: str
    profile_quote: str


class ReviewGap(BaseModel):
    point: str
    advert_quote: str
    advice: str


class AIReview(BaseModel):
    summary: str
    strengths: list[ReviewStrength]
    gaps: list[ReviewGap]
    unchecked: list[str]
    questions: list[str]
    replaced: int
    provider: str
    model: str
    created_at: str
    outdated: bool


class Sponsorship(BaseModel):
    status: str
    label: str
    evidence: str
    confidence: str
    licence: str
    licence_label: str
    licence_names: str
    right_to_work: str
    cautions: list[str]
    sources: list[str]
    checked_at: str


class JobDetail(JobSummary):
    description: str
    last_seen_at: str | None
    match: Match | None
    sponsorship_detail: Sponsorship
    asks: Asks
    ai_review: AIReview | None
    ai_score: int | None
    ai_verdict: str


class Checked(BaseModel):
    job: JobDetail
    problems: list[str]


class SavedIn(BaseModel):
    saved: bool


class AnalyseIn(BaseModel):
    again: bool = False


class HiddenIn(BaseModel):
    hidden: bool


class FollowUpIn(BaseModel):
    due_on: date
    note: Line


class FollowUpPatch(BaseModel):
    done: bool


class FollowUpOut(Out):
    id: int
    due_on: str
    note: str
    done_at: str | None


class TimelineEntry(BaseModel):
    at: str
    kind: str
    text: str


class ApplicationSummary(JobSummary):
    stage: str
    applied_on: str | None
    deadline: str | None
    interview_at: str | None
    next_follow_up: str | None
    moved_at: str


class ApplicationDetail(ApplicationSummary):
    contact_name: str
    contact_email: str
    notes: str
    description: str
    follow_ups: list[FollowUpOut]
    timeline: list[TimelineEntry]


class ManualJob(BaseModel):
    title: Line
    company: Line
    location: OptionalLine = ""
    url: Annotated[OptionalLine, AfterValidator(web_address)] = ""
    description: Annotated[str, StringConstraints(max_length=50_000)] = ""


class ApplicationIn(BaseModel):
    """Either a job already in JobHunt, or one you found somewhere else."""
    job_uid: str | None = None
    job: ManualJob | None = None
    stage: Stage = "shortlisted"


class ApplicationPatch(BaseModel):
    """Only the fields that are sent are changed. Send null to clear a date."""
    model_config = ConfigDict(extra="forbid")
    stage: Stage | Literal["discovered"] | None = None
    applied_on: date | None = None
    deadline: date | None = None
    interview_at: datetime | None = None
    contact_name: OptionalLine | None = None
    contact_email: OptionalLine | None = None


class NoteIn(BaseModel):
    text: Note


class SearchIn(BaseModel):
    name: Line
    terms: Lines
    location: Line
    distance: int = Field(ge=0, le=500)
    max_days: int = Field(ge=1, le=365)
    max_years: int = Field(ge=0, le=50)
    need_sponsorship: bool
    sources: list[Literal[SOURCES]]
    greenhouse_boards: Boards
    lever_sites: Boards
    board_titles: Annotated[Lines, Field(min_length=1)]


class SearchOut(SearchIn, Out):
    id: int
    usable_sources: list[str]


class RunIn(BaseModel):
    search_id: int


class RunOut(Out):
    id: int
    search_id: int | None
    search_name: str
    status: str
    started_at: str
    finished_at: str | None
    found: int
    added: int
    hidden: int
    updated: int
    repeated: int
    problems: list[str]


class EducationItem(Out):
    institution: OptionalLine = ""
    level: Literal["school", "foundation", "bachelor", "master", "doctorate", "other"]
    subject: OptionalLine = ""
    grade: OptionalLine = ""
    end_year: int | None = Field(default=None, ge=1950, le=2100)
    details: LongText = ""


class EmploymentItem(Out):
    employer: Line
    title: Line
    dates: OptionalLine = ""
    description: LongText = ""
    skills: Lines = []


class ProjectItem(Out):
    name: Line
    description: LongText = ""
    skills: Lines = []
    url: Annotated[OptionalLine, AfterValidator(web_address)] = ""


class ProfileIn(BaseModel):
    name: OptionalLine = ""
    email: OptionalLine = ""
    phone: OptionalLine = ""
    website: Annotated[OptionalLine, AfterValidator(web_address)] = ""
    summary: LongText = ""
    work_authorisation: OptionalLine = ""
    salary_min: int | None = Field(default=None, ge=0, le=1_000_000)
    certifications: Lines = []
    achievements: Lines = []
    education: Annotated[list[EducationItem], Field(max_length=20)] = []
    employment: Annotated[list[EmploymentItem], Field(max_length=30)] = []
    projects: Annotated[list[ProjectItem], Field(max_length=30)] = []
    skills: Lines = []
    target_titles: Lines = []
    locations: Lines = []
    years_experience: int | None = Field(default=None, ge=0, le=60)
    needs_sponsorship: bool = False


class ProfileOut(ProfileIn, Out):
    updated_at: str | None = None


CleanText = Annotated[str, AfterValidator(clean), StringConstraints(strip_whitespace=True, max_length=1000)]


class CVEntry(BaseModel):
    title: CleanText
    subtitle: CleanText = ""
    link: Annotated[CleanText, AfterValidator(web_address)] = ""
    points: Annotated[list[CleanText], Field(max_length=30)] = []
    include: bool = True


class CVContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: CleanText = ""
    contact: Annotated[list[CleanText], Field(max_length=8)] = []
    summary: Annotated[str, AfterValidator(clean), StringConstraints(strip_whitespace=True, max_length=3000)] = ""
    skills: Annotated[list[CleanText], Field(max_length=100)] = []
    projects: Annotated[list[CVEntry], Field(max_length=30)] = []
    employment: Annotated[list[CVEntry], Field(max_length=30)] = []
    education: Annotated[list[CVEntry], Field(max_length=20)] = []
    certifications: Annotated[list[CleanText], Field(max_length=50)] = []
    achievements: Annotated[list[CleanText], Field(max_length=50)] = []


class LetterContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: CleanText = ""
    contact: Annotated[list[CleanText], Field(max_length=8)] = []
    date: CleanText = ""
    employer: CleanText = ""
    greeting: CleanText = ""
    body: Annotated[str, AfterValidator(clean), StringConstraints(strip_whitespace=True, max_length=10_000)] = ""
    closing: CleanText = ""


class DocumentSummary(Out):
    id: int
    kind: Literal["upload", "cv", "letter"]
    title: str
    job_uid: str | None
    job_title: str
    company: str
    status: Literal["original", "draft", "approved"]
    file_name: str | None
    file_size: int | None
    written_by: str
    created_at: str
    updated_at: str


class DocumentDetail(DocumentSummary):
    content: dict | None
    text: str
    notes: list[str]
    warnings: list[str]


class DocumentIn(BaseModel):
    title: Line
    content: dict


class ApproveIn(BaseModel):
    accept_warnings: bool = False


class WriteIn(BaseModel):
    kind: Literal["cv", "letter"]
    use_ai: bool = False


class AgentInfo(BaseModel):
    name: str
    title: str
    responsibility: str
    asks_first: str
    tools: list[str]


class StepOut(Out):
    id: int
    name: str
    agent: str
    status: str
    attempts: int
    error: str
    log: list[dict[str, str]]
    started_at: str
    finished_at: str | None


class AgentRunSummary(Out):
    id: int
    workflow: str
    title: str
    trigger: str
    job_uid: str | None
    status: Literal["queued", "running", "cancelling", "waiting", "succeeded", "partial", "failed", "cancelled"]
    summary: str
    created_at: str
    started_at: str | None
    finished_at: str | None


class AgentRunDetail(AgentRunSummary):
    steps: list[StepOut]
    problems: list[str]
    documents: list[int]
    practice_id: int | None


class ApprovalOut(Out):
    id: int
    run_id: int
    kind: Literal["shortlist", "follow_up", "interview", "continue"]
    job_uid: str | None
    title: str
    reason: str
    status: Literal["pending", "approved", "rejected", "expired"]
    created_at: str
    decided_at: str | None


class DecisionIn(BaseModel):
    approve: bool
    prepare: bool = False  # after shortlisting, also draft a CV and a letter
    use_ai: bool = False


class PrepareIn(BaseModel):
    use_ai: bool = False


class ScheduleOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    suggest: int = Field(default=5, ge=0, le=20)
    min_score: int = Field(default=60, ge=0, le=100)
    min_salary: int | None = Field(default=None, ge=0, le=1_000_000)
    ai_reviews: int = Field(default=0, ge=0, le=10)


class ScheduleIn(BaseModel):
    name: Line
    workflow: Literal["daily", "follow_ups", "strategy"]
    search_id: int | None = None
    repeat: Literal["daily", "weekdays", "weekly", "hours"]
    at: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")] = "08:00"
    every_hours: int = Field(default=6, ge=1, le=168)
    options: ScheduleOptions = ScheduleOptions()
    enabled: bool = False


class ScheduleOut(ScheduleIn, Out):
    id: int
    last_run_at: str | None
    next_run_at: str | None


class Automation(BaseModel):
    paused: bool
    schedules: list[ScheduleOut]


class PausedIn(BaseModel):
    paused: bool


class WeekCount(BaseModel):
    week: str
    applications: int


class PracticeIn(BaseModel):
    job_uid: str | None = None
    kinds: Annotated[list[Literal["technical", "behavioural", "project"]], Field(min_length=1, max_length=3)] = ["technical", "behavioural", "project"]
    count: int = Field(default=8, ge=1, le=20)
    use_ai: bool = False


class AnswerIn(BaseModel):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
    use_ai: bool = False


class PracticeFeedback(BaseModel):
    score: int | None
    good: list[str]
    missing: list[str]
    tips: list[str]
    comment: str
    comment_by: str
    follow_up: str = ""


class PracticeQuestion(BaseModel):
    id: int
    kind: Literal["technical", "behavioural", "project"]
    skill: str
    text: str
    outline: list[str]
    answer: str
    feedback: PracticeFeedback | None
    written_by: str = ""


class PracticeResult(BaseModel):
    answered: int
    total: int
    average: float | None
    by_kind: dict[str, float]
    practise: list[str]


class PracticeSummary(BaseModel):
    id: int
    title: str
    job_uid: str | None
    created_at: str
    finished_at: str | None
    result: PracticeResult


class PracticeDetail(PracticeSummary):
    questions: list[PracticeQuestion]


class InterviewTopic(BaseModel):
    skill: str
    status: Literal["have", "related", "missing"]
    sentence: str
    practice: list[str]


class TalkingPoint(BaseModel):
    name: str
    skills: list[str]


class InterviewGuide(BaseModel):
    topics: list[InterviewTopic]
    projects: list[TalkingPoint]
    ask_them: list[str]


class OutcomeRow(BaseModel):
    name: str
    applications: int
    interviews: int
    enough: bool


class OutcomeGroup(BaseModel):
    title: str
    rows: list[OutcomeRow]


class Advice(BaseModel):
    title: str
    reason: str
    link: str


class Analytics(BaseModel):
    applications: int
    replies: int
    interviews: int
    offers: int
    waiting: int
    reply_days: int | None
    last_two_weeks: int
    groups: list[OutcomeGroup]
    weekly: list[WeekCount]
    practice: PracticeResult
    advice: list[Advice]
    priorities: list[Advice]


class MailIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=50_000)]


class MailMatch(BaseModel):
    uid: str
    title: str
    company: str
    stage: str


class MailOut(BaseModel):
    kind: str
    label: str
    evidence: str
    matches: list[MailMatch]
    stage: str | None
    date: str | None
    note: str


class MessageIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    conversation_id: int | None = None
    job_uid: str | None = None  # the job that is open, so that "this job" is clear


class MessageOut(Out):
    id: int
    role: Literal["you", "assistant"]
    text: str
    tool: str
    cards: list[dict]
    action: dict | None
    written_by: str
    created_at: str


class ConversationSummary(Out):
    id: int
    title: str
    updated_at: str


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]
    focus: str  # the job it is about, in words


class ConfirmIn(BaseModel):
    confirm: bool


class SetupStep(BaseModel):
    key: str
    title: str
    text: str
    link: str
    done: bool
    optional: bool


class Setup(BaseModel):
    steps: list[SetupStep]
    finished: bool  # every step that is not optional is done
    hidden: bool


class HiddenSetupIn(BaseModel):
    hidden: bool


class CompanyBoard(BaseModel):
    name: str
    source: Literal["greenhouse", "lever"]
    board: str
    about: str


class Backup(BaseModel):
    name: str
    size: int
    at: str


class ErrorEntry(BaseModel):
    at: str
    where: str
    message: str
    detail: str
    count: int


class ErrorIn(BaseModel):
    """An error that happened in the browser."""
    where: Annotated[str, StringConstraints(max_length=200)]
    message: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    detail: Annotated[str, StringConstraints(max_length=8000)] = ""


class Diagnostics(BaseModel):
    version: str
    python: str
    system: str
    database_mb: float
    jobs: int
    errors: list[ErrorEntry]


class StageCount(BaseModel):
    stage: str
    count: int


class DatedItem(BaseModel):
    uid: str
    title: str
    company: str
    kind: str
    date: str
    text: str


class Dashboard(BaseModel):
    metrics: dict[str, int]
    pipeline: list[StageCount]
    activity: list[WeekCount]
    upcoming: list[DatedItem]
    attention: list[DatedItem]
    recent: list[JobSummary]
    recommended: list[JobSummary]
    runs: list[RunOut]
    agent_runs: list[AgentRunSummary]
    approvals: int
    summary: str
    has_profile: bool


class SourceStatus(BaseModel):
    name: str
    ready: bool
    needs: list[str]


class SettingsOut(BaseModel):
    sources: list[SourceStatus]
    register_downloaded_at: str | None
    register_employers: int | None
    follow_up_days: int
    database: str


class AIStatus(Out):
    provider: str
    model: str
    local: bool
    ready: bool
    detail: str


class GapJob(BaseModel):
    uid: str
    title: str
    company: str


class SkillGap(BaseModel):
    skill: str
    required: int
    other: int
    reason: str
    jobs: list[GapJob]


class SkillStrength(BaseModel):
    skill: str
    jobs: int
    shown: bool


class SkillGaps(BaseModel):
    considered: int
    gaps: list[SkillGap]
    strengths: list[SkillStrength]


class EmployerCheck(BaseModel):
    company: str
    licence: str
    label: str
    names: str
    problem: str
