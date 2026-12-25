"""Database tables.

`jobs` and `history` belong to jobhunt_core.storage and are shared with the
command line. Dates are ISO text in local time because that is how those tables
already store them, and one format keeps comparisons simple.
"""

from __future__ import annotations

from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Table, Text, UniqueConstraint, false, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {str: Text}


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("jobs_status_idx", "status"), Index("jobs_same_idx", "same_job"),
                      Index("jobs_first_seen_idx", "first_seen"))

    # SQLite reports the existing TEXT PRIMARY KEY as nullable. Saying so keeps migrations quiet.
    uid: Mapped[str] = mapped_column(primary_key=True, nullable=True)
    source: Mapped[str]
    title: Mapped[str]
    company: Mapped[str | None]
    location: Mapped[str | None]
    url: Mapped[str | None]
    posted: Mapped[str | None]
    description: Mapped[str | None]
    score: Mapped[int | None]
    verdict: Mapped[str | None]
    pitch: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="new")
    first_seen: Mapped[str]
    updated_at: Mapped[str]
    salary: Mapped[str | None]
    closes: Mapped[str | None]
    full_text: Mapped[int | None]
    same_job: Mapped[str | None]
    sponsorship: Mapped[str | None]
    sponsorship_note: Mapped[str | None]
    licence: Mapped[str | None]
    licence_name: Mapped[str | None]
    notes: Mapped[str | None]
    # Added by the web application
    saved_at: Mapped[str | None]
    last_seen_at: Mapped[str | None]
    sponsorship_checked_at: Mapped[str | None]
    enriched_at: Mapped[str | None]
    work_mode: Mapped[str | None]
    level: Mapped[str | None]
    employment_type: Mapped[str | None]
    salary_min: Mapped[int | None]
    salary_max: Mapped[int | None]


# No primary key, so this is a plain table and not a mapped class.
history = Table(
    "history", Base.metadata,
    Column("uid", Text, ForeignKey("jobs.uid"), nullable=False),
    Column("status", Text, nullable=False),
    Column("at", Text, nullable=False),
    Index("history_uid_idx", "uid"),
)


class Application(Base):
    """Details of an application. Its stage is `jobs.status`, so there is only one copy of it."""
    __tablename__ = "applications"

    job_uid: Mapped[str] = mapped_column(ForeignKey("jobs.uid"), primary_key=True)
    applied_on: Mapped[str | None]
    deadline: Mapped[str | None]
    interview_at: Mapped[str | None]
    contact_name: Mapped[str | None]
    contact_email: Mapped[str | None]


class FollowUp(Base):
    __tablename__ = "follow_ups"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_uid: Mapped[str] = mapped_column(ForeignKey("jobs.uid"), index=True)
    due_on: Mapped[str] = mapped_column(index=True)
    note: Mapped[str]
    done_at: Mapped[str | None]
    created_at: Mapped[str]


class Activity(Base):
    """Timeline entries other than stage changes, which live in `history`."""
    __tablename__ = "activity"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_uid: Mapped[str] = mapped_column(ForeignKey("jobs.uid"), index=True)
    text: Mapped[str]
    at: Mapped[str]


class JobSearch(Base):
    __tablename__ = "job_searches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    terms: Mapped[list] = mapped_column(JSON)
    location: Mapped[str]
    distance: Mapped[int]
    max_days: Mapped[int]
    max_years: Mapped[int]
    need_sponsorship: Mapped[bool] = mapped_column(Boolean)
    sources: Mapped[list] = mapped_column(JSON)
    greenhouse_boards: Mapped[list] = mapped_column(JSON)
    lever_sites: Mapped[list] = mapped_column(JSON)
    board_titles: Mapped[list] = mapped_column(JSON)
    updated_at: Mapped[str]


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    search_id: Mapped[int | None] = mapped_column(ForeignKey("job_searches.id", ondelete="SET NULL"))
    search_name: Mapped[str]
    status: Mapped[str]  # running, succeeded, partial, failed
    started_at: Mapped[str] = mapped_column(index=True)
    finished_at: Mapped[str | None]
    found: Mapped[int] = mapped_column(server_default="0")
    added: Mapped[int] = mapped_column(server_default="0")
    hidden: Mapped[int] = mapped_column(server_default="0")
    updated: Mapped[int] = mapped_column(server_default="0")
    repeated: Mapped[int] = mapped_column(server_default="0")
    problems: Mapped[list] = mapped_column(JSON)


OWNER = 1  # The only person who uses this installation. docs/MULTI_USER.md says what would replace it.


class CandidateProfile(Base):
    __tablename__ = "candidate_profile"

    id: Mapped[int] = mapped_column(primary_key=True)
    skills: Mapped[list] = mapped_column(JSON)
    target_titles: Mapped[list] = mapped_column(JSON)
    locations: Mapped[list] = mapped_column(JSON)
    years_experience: Mapped[int | None]
    needs_sponsorship: Mapped[bool] = mapped_column(Boolean, server_default=false())
    updated_at: Mapped[str]
    name: Mapped[str] = mapped_column(server_default="")
    email: Mapped[str] = mapped_column(server_default="")
    phone: Mapped[str] = mapped_column(server_default="")
    website: Mapped[str] = mapped_column(server_default="")
    summary: Mapped[str] = mapped_column(server_default="")
    work_authorisation: Mapped[str] = mapped_column(server_default="")
    salary_min: Mapped[int | None]
    certifications: Mapped[list] = mapped_column(JSON, server_default=text("'[]'"))
    achievements: Mapped[list] = mapped_column(JSON, server_default=text("'[]'"))

    education: Mapped[list[Education]] = relationship(order_by="Education.position", cascade="all, delete-orphan")
    employment: Mapped[list[Employment]] = relationship(order_by="Employment.position", cascade="all, delete-orphan")
    projects: Mapped[list[Project]] = relationship(order_by="Project.position", cascade="all, delete-orphan")


class Education(Base):
    __tablename__ = "education"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("candidate_profile.id"), index=True)
    position: Mapped[int]
    institution: Mapped[str]
    level: Mapped[str]  # school, foundation, bachelor, master, doctorate, other
    subject: Mapped[str]
    grade: Mapped[str]
    end_year: Mapped[int | None]
    details: Mapped[str]


class Employment(Base):
    __tablename__ = "employment"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("candidate_profile.id"), index=True)
    position: Mapped[int]
    employer: Mapped[str]
    title: Mapped[str]
    dates: Mapped[str]
    description: Mapped[str]
    skills: Mapped[list] = mapped_column(JSON)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("candidate_profile.id"), index=True)
    position: Mapped[int]
    name: Mapped[str]
    description: Mapped[str]
    skills: Mapped[list] = mapped_column(JSON)
    url: Mapped[str]


class JobAnalysis(Base):
    """What an AI model said about a job, kept so that the same question is never asked twice."""
    __tablename__ = "job_analyses"
    __table_args__ = (UniqueConstraint("job_uid", "input_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    job_uid: Mapped[str] = mapped_column(ForeignKey("jobs.uid"), index=True)
    input_hash: Mapped[str]  # covers the prompt, the model, the profile and the advert
    provider: Mapped[str]
    model: Mapped[str]
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[str]


class Document(Base):
    """A file you uploaded, or a CV or letter written for one job.

    An upload is never changed. A written document stays a draft until you approve it.
    """
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # upload, cv, letter
    title: Mapped[str]
    job_uid: Mapped[str | None] = mapped_column(ForeignKey("jobs.uid"), index=True)
    status: Mapped[str]  # original, draft, approved
    file_name: Mapped[str | None]  # what you called it, only for showing
    stored_name: Mapped[str | None]  # what it is called in data/documents
    file_size: Mapped[int | None]
    extracted_text: Mapped[str | None]  # read from an upload
    content: Mapped[dict | None] = mapped_column(JSON)  # a written document
    written_by: Mapped[str] = mapped_column(server_default="")  # "rules" or the model's name
    notes: Mapped[list] = mapped_column(JSON, server_default=text("'[]'"))
    created_at: Mapped[str]
    updated_at: Mapped[str]


class AgentRun(Base):
    """One run of a workflow. `state` holds what each finished step produced, so a run can stop and go on later."""
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    workflow: Mapped[str]
    title: Mapped[str]
    trigger: Mapped[str]  # manual, schedule, approval
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("automation_schedules.id", ondelete="SET NULL"))
    job_uid: Mapped[str | None] = mapped_column(ForeignKey("jobs.uid"), index=True)
    status: Mapped[str] = mapped_column(index=True)  # queued, running, waiting, succeeded, partial, failed, cancelled
    input: Mapped[dict] = mapped_column(JSON)
    state: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[str] = mapped_column(server_default="")
    restarts: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[str]
    started_at: Mapped[str | None]
    finished_at: Mapped[str | None]

    steps: Mapped[list[AgentStep]] = relationship(order_by="AgentStep.id", cascade="all, delete-orphan")


class AgentStep(Base):
    """One agent's turn in a run."""
    __tablename__ = "agent_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    name: Mapped[str]
    agent: Mapped[str]
    status: Mapped[str]  # running, succeeded, failed, waiting
    attempts: Mapped[int] = mapped_column(server_default="0")
    input: Mapped[dict] = mapped_column(JSON)
    output: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str] = mapped_column(server_default="")
    log: Mapped[list] = mapped_column(JSON)
    started_at: Mapped[str]
    finished_at: Mapped[str | None]


class Approval(Base):
    """Something an agent would like to do. It happens only if you say yes."""
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    kind: Mapped[str]  # shortlist, follow_up, continue
    job_uid: Mapped[str | None] = mapped_column(ForeignKey("jobs.uid"), index=True)
    title: Mapped[str]
    reason: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(index=True)  # pending, approved, rejected, expired
    created_at: Mapped[str]
    decided_at: Mapped[str | None]


class Schedule(Base):
    __tablename__ = "automation_schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    workflow: Mapped[str]
    search_id: Mapped[int | None] = mapped_column(ForeignKey("job_searches.id", ondelete="SET NULL"))
    repeat: Mapped[str]  # daily, weekdays, weekly, hours
    at: Mapped[str]  # HH:MM
    every_hours: Mapped[int]
    options: Mapped[dict] = mapped_column(JSON)
    enabled: Mapped[bool] = mapped_column(Boolean)
    last_run_at: Mapped[str | None]
    next_run_at: Mapped[str | None] = mapped_column(index=True)


class Setting(Base):
    """Small choices made in the browser, such as pausing all automation."""
    __tablename__ = "user_settings"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class InterviewSession(Base):
    """One practice interview. `questions` holds each question with your answer and the feedback on it."""
    __tablename__ = "interview_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_uid: Mapped[str | None] = mapped_column(ForeignKey("jobs.uid"), index=True)
    title: Mapped[str]
    questions: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[str]
    updated_at: Mapped[str]
    finished_at: Mapped[str | None]


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    focus_uid: Mapped[str | None] = mapped_column(ForeignKey("jobs.uid"))  # the job that "this job" means
    listed: Mapped[list] = mapped_column(JSON)  # the jobs last shown, so that "the second one" works
    created_at: Mapped[str]
    updated_at: Mapped[str]

    messages: Mapped[list[ChatMessage]] = relationship(order_by="ChatMessage.id", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str]  # you, assistant
    text: Mapped[str]
    tool: Mapped[str] = mapped_column(server_default="")  # what was used to answer
    cards: Mapped[list] = mapped_column(JSON)  # jobs, scores and lists to show with the text
    action: Mapped[dict | None] = mapped_column(JSON)  # something to do if you confirm it
    written_by: Mapped[str] = mapped_column(server_default="rules")
    created_at: Mapped[str]
