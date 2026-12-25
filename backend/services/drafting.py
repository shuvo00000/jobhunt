"""Drafting a CV or letter for a job. Used by the browser and by the preparation agent."""

from __future__ import annotations

from sqlalchemy.orm import Session

from jobhunt_core.storage import now

from ..ai import providers, writer
from ..models import Document, Job
from ..schemas import CVContent, LetterContent
from . import applications, writing
from .matching import Matcher

NAMES = {"cv": "CV", "letter": "Cover letter"}
CONTENT = {"cv": CVContent, "letter": LetterContent}


def draft(session: Session, job: Job, matcher: Matcher, kind: str, model: providers.Provider | None = None) -> Document:
    """Write a draft from the profile only, and commit it. Without a model, the person's own words are used."""
    notes, written_by = [], "rules"
    if model:
        status = model.status()
        if not status.ready:
            raise providers.AIUnavailable(status.detail)
        written_by = status.model
        with providers.one_at_a_time:
            if kind == "cv":
                content, changed, refused = writer.improve_cv(job, matcher, model)
                notes.append(f"{changed} {'line was' if changed == 1 else 'lines were'} reworded." if changed
                             else "The model suggested nothing better, so your own words were kept.")
                if refused:
                    notes.append(f"{refused} suggested {'line was' if refused == 1 else 'lines were'} refused for adding or losing something, "
                                 "so your own words were kept there.")
            else:
                content, removed = writer.write_letter(job, matcher, model)
                if removed:
                    notes.append(f"{removed} {'sentence was' if removed == 1 else 'sentences were'} removed for saying something that is not in your profile.")
    elif kind == "cv":
        content = writing.build_cv(job, matcher)
    else:
        content = writing.build_letter(job, matcher)
        notes.append("This is a plain start built from your profile. Say in your own words why you want this job.")
    content = CONTENT[kind].model_validate(content).model_dump()  # also removes characters that files cannot hold
    document = Document(kind=kind, title=f"{NAMES[kind]} for {job.title}"[:200], job_uid=job.uid, status="draft", content=content, written_by=written_by,
                        notes=notes, created_at=now(), updated_at=now())
    session.add(document)
    if job.status in applications.STAGES:
        applications.record(session, job.uid, f"{NAMES[kind]} drafted")
    session.commit()
    return document
