"""Interview practice, outcome analysis, and reading an email."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core.storage import now

from ..ai import interviewer, providers
from ..deps import JobDep, MatcherDep, SessionDep
from ..models import InterviewSession, Job
from ..schemas import Analytics, AnswerIn, InterviewGuide, MailIn, MailOut, PracticeDetail, PracticeIn, PracticeSummary
from ..services import dashboard, interviews, mail, strategy

router = APIRouter(prefix="/api", tags=["interviews"])


@router.get("/jobs/{uid}/interview", response_model=InterviewGuide)
def interview_guide(job: JobDep, matcher: MatcherDep):
    """What to prepare for one job. This needs a profile."""
    _needs_profile(matcher)
    return interviews.overview(job, matcher)


@router.get("/interviews", response_model=list[PracticeSummary])
def list_practice(session: SessionDep, job_uid: str = ""):
    query = select(InterviewSession).order_by(InterviewSession.id.desc()).limit(50)
    return [_summary(row) for row in session.scalars(query.where(InterviewSession.job_uid == job_uid) if job_uid else query)]


@router.post("/interviews", response_model=PracticeDetail, status_code=201)
def start_practice(body: PracticeIn, session: SessionDep, matcher: MatcherDep):
    _needs_profile(matcher)
    job = session.get(Job, body.job_uid) if body.job_uid else None
    if body.job_uid and not job:
        raise HTTPException(404, "Job not found")
    return _detail(_ask(lambda: interviewer.create(session, job, matcher, list(dict.fromkeys(body.kinds)), body.count, providers.current() if body.use_ai else None)))


@router.get("/interviews/{session_id}", response_model=PracticeDetail)
def get_practice(session_id: int, session: SessionDep):
    return _detail(_find(session, session_id))


@router.post("/interviews/{session_id}/questions/{question_id}", response_model=PracticeDetail)
def answer_question(session_id: int, question_id: int, body: AnswerIn, session: SessionDep):
    """Save an answer and get feedback. Answering again replaces the earlier answer."""
    row = _find(session, session_id)
    question = next((item for item in row.questions if item["id"] == question_id), None)
    if not question:
        raise HTTPException(404, "Question not found")
    given = interviews.feedback(question, body.answer)
    if body.use_ai:
        given = _ask(lambda: interviewer.comment(question, body.answer, given, providers.current()))
    session.refresh(row)  # another answer may have been saved while the model was writing
    row.questions = [{**item, "answer": body.answer, "feedback": given} if item["id"] == question_id else item for item in row.questions]
    row.updated_at = now()
    if all(item["feedback"] for item in row.questions):
        row.finished_at = row.finished_at or now()
    session.commit()
    return _detail(row)


@router.delete("/interviews/{session_id}", status_code=204)
def delete_practice(session_id: int, session: SessionDep):
    session.delete(_find(session, session_id))
    session.commit()
    return Response(status_code=204)


@router.get("/analytics", response_model=Analytics)
def analytics(session: SessionDep, matcher: MatcherDep):
    results, practised = strategy.outcomes(session, matcher), strategy.practice(session)
    return {**results, "weekly": dashboard.build(session)["activity"], "practice": practised, "advice": strategy.advice(results, practised), "priorities": strategy.priorities(session, matcher)}


@router.post("/mail/read", response_model=MailOut)
def read_mail(body: MailIn, session: SessionDep):
    """Suggest what an email means for an application. The email is not stored, and nothing is changed."""
    return mail.understand(session, mail.parse(body.text))


def _needs_profile(matcher) -> None:
    if not matcher.ready:
        raise HTTPException(400, "Fill in your profile first. Questions are chosen from it and from the advert.")


def _find(session: Session, session_id: int) -> InterviewSession:
    row = session.get(InterviewSession, session_id)
    if not row:
        raise HTTPException(404, "Practice interview not found")
    return row


def _summary(row: InterviewSession) -> dict:
    return {"id": row.id, "title": row.title, "job_uid": row.job_uid, "created_at": row.created_at, "finished_at": row.finished_at, "result": interviews.summarise(row.questions)}


def _detail(row: InterviewSession) -> dict:
    return {**_summary(row), "questions": row.questions}


def _ask(work):
    try:
        return work()
    except providers.AIUnavailable as error:
        raise HTTPException(503, str(error)) from None
    except providers.AIFailed as error:
        raise HTTPException(502, str(error)) from None
