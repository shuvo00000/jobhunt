"""Talking to the assistant, and confirming what it offers to do."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core.storage import now

from ..agents.orchestrator import NotPossible, Orchestrator
from ..ai import chat, interviewer, providers
from ..deps import MatcherDep, OrchestratorDep, SessionDep
from ..models import ChatMessage, Conversation, FollowUp, Job
from ..schemas import ConfirmIn, ConversationDetail, ConversationSummary, MessageIn, ScheduleOptions
from ..services import applications, assistant, drafting
from ..services.matching import Matcher

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(session: SessionDep):
    return session.scalars(select(Conversation).order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(50)).all()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: int, session: SessionDep):
    return _detail(session, _find(session, conversation_id))


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, session: SessionDep):
    session.delete(_find(session, conversation_id))
    session.commit()
    return Response(status_code=204)


@router.post("/messages", response_model=ConversationDetail)
def send(body: MessageIn, session: SessionDep, matcher: MatcherDep):
    """Say something to the assistant. The reply is the last message of the conversation that comes back."""
    if body.conversation_id:
        conversation = _find(session, body.conversation_id)
    else:
        conversation = Conversation(title=body.text[:80], listed=[], created_at=now(), updated_at=now())
        session.add(conversation)
    if body.job_uid:
        if not session.get(Job, body.job_uid):
            raise HTTPException(404, "Job not found")
        conversation.focus_uid = body.job_uid
    conversation.messages.append(_message("you", body.text))
    session.commit()  # so that nothing is locked while a model thinks

    reply = _reply(session, conversation, matcher, body.text)
    conversation.messages.append(_message("assistant", reply.text, tool=reply.tool, cards=reply.cards, action=reply.action, written_by=reply.written_by))
    conversation.updated_at = now()
    session.commit()
    return _detail(session, conversation)


@router.post("/messages/{message_id}/action", response_model=ConversationDetail)
def confirm(message_id: int, body: ConfirmIn, session: SessionDep, matcher: MatcherDep, orchestrator: OrchestratorDep):
    """Do what a reply offered, or turn it down. This is the only way in which the assistant changes something."""
    message = session.get(ChatMessage, message_id)
    if not message or not message.action:
        raise HTTPException(404, "There is nothing to confirm here")
    if message.action["status"] != "offered":
        raise HTTPException(409, "This was already answered")
    result = _perform(session, message.action, matcher, orchestrator) if body.confirm else {"status": "declined", "result": "Not done."}
    message.action = {**message.action, **result}
    session.commit()
    return _detail(session, session.get(Conversation, message.conversation_id))


def _reply(session: Session, conversation: Conversation, matcher: Matcher, text: str) -> assistant.Reply:
    job, candidates = assistant.find_job(session, conversation, text)
    if job:
        conversation.focus_uid = job.uid
    turn = assistant.Turn(session, conversation, matcher, text, job)
    model = providers.current()
    tool = assistant.recognise(text)
    if tool == "draft_document" or not tool:  # the status is asked for only when it matters, because that takes a moment
        status = model.status()
        turn.model = status.model if status.ready else ""
    if tool:
        return assistant.answer(turn, tool, candidates)
    if not turn.model:
        reply = assistant.what_i_can_do(turn)
        reply.text = "I did not understand that. Open questions need an AI model, which is not available. Without one, you can ask:"
        return reply
    session.commit()
    try:
        if tool := chat.pick_tool(text, model):
            return assistant.answer(turn, tool, candidates)
        if answer := chat.talk(turn, model):
            return assistant.Reply(answer, "", written_by=turn.model)
    except (providers.AIFailed, providers.AIUnavailable) as error:
        return assistant.Reply(f"The model could not answer. {error}")
    return assistant.Reply("I could not answer that without guessing about you. Try asking it another way.")


def _perform(session: Session, action: dict, matcher: Matcher, orchestrator: Orchestrator) -> dict:
    """Carry out a confirmed action. Returns what really happened."""
    details, kind = action["details"], action["kind"]
    job = session.get(Job, details["uid"]) if "uid" in details else None
    if "uid" in details and not job:
        return _done("This job is no longer there.", status="failed")
    path = f"/applications/{assistant.quote(job.uid, safe='')}" if job else ""
    if kind == "stage":
        applications.set_stage(session, job, details["stage"])
        return _done(f"Moved to {details['stage']}.", path)
    if kind == "follow_up":
        if job.status not in applications.STAGES:
            return _done("This job is not in your applications any more.", status="failed")
        session.add(FollowUp(job_uid=job.uid, due_on=details["due_on"], note=details["note"], created_at=now()))
        applications.record(session, job.uid, f"Follow-up planned for {details['due_on']}: {details['note']}")
        return _done(f"Planned for {date.fromisoformat(details['due_on']):%d %B}.", path)
    if kind == "search":
        try:
            orchestrator.queue(session, "daily", {**ScheduleOptions().model_dump(), "search_id": details["search_id"]}, "manual", "Search asked for in the assistant")
        except NotPossible as error:
            return _done(str(error), "/automation", "failed")
        return _done("Searching now. The Automation Centre shows how it is going.", "/automation")
    model = providers.current()
    ready = model.status().ready
    if kind == "practice":
        row = interviewer.create(session, job, matcher, ["technical", "behavioural", "project"], 8)
        return _done(f"Ready, with {len(row.questions)} questions.", f"/interviews/{row.id}")
    try:
        document = drafting.draft(session, job, matcher, details["document"], model if ready else None)
        return _done("Drafted. Check every line before you approve it.", f"/documents/{document.id}")
    except (providers.AIFailed, providers.AIUnavailable) as error:
        document = drafting.draft(session, job, matcher, details["document"])
        return _done(f"Drafted in your own words, because the model did not manage it: {error}", f"/documents/{document.id}")


def _done(result: str, to: str = "", status: str = "done") -> dict:
    return {"status": status, "result": result, "to": to}


def _message(role: str, text: str, **more) -> ChatMessage:
    return ChatMessage(**{"role": role, "text": text, "tool": "", "cards": [], "written_by": "rules", "created_at": now(), **more})


def _find(session: Session, conversation_id: int) -> Conversation:
    conversation = session.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    return conversation


def _detail(session: Session, conversation: Conversation) -> dict:
    job = session.get(Job, conversation.focus_uid) if conversation.focus_uid else None
    return {"id": conversation.id, "title": conversation.title, "updated_at": conversation.updated_at, "messages": conversation.messages,
            "focus": f"{job.title}{f' at {job.company}' if job.company else ''}" if job else ""}
