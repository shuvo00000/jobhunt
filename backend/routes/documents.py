"""Uploaded files, and CVs and letters written for one job."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import select

from jobhunt_core.storage import now

from ..ai import providers
from ..deps import FilesDep, JobDep, MatcherDep, SessionDep
from ..models import Document, Job
from ..schemas import (ApproveIn, DocumentDetail, DocumentIn, DocumentSummary, ProfileIn, WriteIn)
from ..services import applications, cv_reader, drafting, export, files, writing
from ..services.drafting import CONTENT, NAMES

router = APIRouter(prefix="/api", tags=["documents"])


def get_document(document_id: int, session: SessionDep) -> Document:
    document = session.get(Document, document_id)
    if not document:
        raise HTTPException(404, "Document not found")
    return document


def get_written(document: Annotated[Document, Depends(get_document)]) -> Document:
    if document.kind == "upload":
        raise HTTPException(409, "This is an uploaded file. It is kept exactly as it is.")
    return document


DocumentDep = Annotated[Document, Depends(get_document)]
WrittenDep = Annotated[Document, Depends(get_written)]


@router.get("/documents", response_model=list[DocumentSummary])
def list_documents(session: SessionDep, job_uid: str = ""):
    query = select(Document).order_by(Document.updated_at.desc(), Document.id.desc())
    return [_summary(session, item) for item in session.scalars(query.where(Document.job_uid == job_uid) if job_uid else query)]


@router.post("/documents/upload", response_model=DocumentDetail, status_code=201)
def upload(file: Annotated[UploadFile, File()], session: SessionDep, matcher: MatcherDep, folder: FilesDep, job_uid: Annotated[str, Form()] = ""):
    """Store a PDF or Word file, up to 5 MB. Link it to a job to attach it to that application."""
    if job_uid and not session.get(Job, job_uid):
        raise HTTPException(404, "Job not found")
    name = Path((file.filename or "").replace("\\", "/")).name[:200]
    data = file.file.read(files.MAX_BYTES + 1)
    try:
        extension, text = files.read_upload(name, data)
    except files.BadFile as error:
        raise HTTPException(422, str(error)) from None
    document = Document(kind="upload", title=Path(name).stem or "Document", job_uid=job_uid or None, status="original", file_name=name, file_size=len(data),
                        stored_name=files.store(folder, extension, data), extracted_text=text, created_at=now(), updated_at=now(),
                        notes=[] if text else ["No text was found. If this is a scan, it can be kept here but not read."])
    session.add(document)
    _record(session, job_uid, f"File attached: {name}")
    session.commit()
    return _detail(session, document, matcher)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def read_document(document: DocumentDep, session: SessionDep, matcher: MatcherDep):
    return _detail(session, document, matcher)


@router.get("/documents/{document_id}/file")
def download_original(document: DocumentDep, folder: FilesDep):
    path = folder / (document.stored_name or "missing")
    if not document.stored_name or not path.is_file():
        raise HTTPException(404, "The file is no longer on this computer")
    return FileResponse(path, media_type=files.TYPES[path.suffix], filename=document.file_name, headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document: DocumentDep, session: SessionDep, folder: FilesDep):
    stored = document.stored_name
    session.delete(document)
    session.commit()
    if stored:
        (folder / stored).unlink(missing_ok=True)
    return Response(status_code=204)


@router.get("/documents/{document_id}/profile", response_model=ProfileIn)
def suggest_profile(document: DocumentDep):
    """Suggest profile entries from an uploaded CV. Nothing is saved: the person checks them in the profile form."""
    if document.kind != "upload" or not document.extracted_text:
        raise HTTPException(409, "There is no text to read in this document")
    return ProfileIn.model_validate(cv_reader.read_cv(document.extracted_text))


@router.post("/jobs/{uid}/documents", response_model=DocumentDetail, status_code=201)
def write_document(body: WriteIn, job: JobDep, session: SessionDep, matcher: MatcherDep):
    """Draft a CV or a letter for this job, from the profile only."""
    if not matcher.ready:
        raise HTTPException(400, "Fill in your profile first. Documents are written from it and from nothing else.")
    try:
        document = drafting.draft(session, job, matcher, body.kind, providers.current() if body.use_ai else None)
    except providers.AIUnavailable as error:
        raise HTTPException(503, str(error)) from None
    except providers.AIFailed as error:
        raise HTTPException(502, str(error)) from None
    return _detail(session, document, matcher)


@router.get("/jobs/{uid}/cv-advice", response_model=list[str])
def cv_advice(job: JobDep, matcher: MatcherDep):
    return writing.advice(job, matcher) if matcher.ready else []


@router.put("/documents/{document_id}", response_model=DocumentDetail)
def edit_document(body: DocumentIn, document: WrittenDep, session: SessionDep, matcher: MatcherDep):
    """Save changes. An approved document becomes a draft again, because what you approved has changed."""
    try:
        content = CONTENT[document.kind].model_validate(body.content).model_dump()
    except ValidationError as error:
        first = error.errors()[0]
        raise HTTPException(422, f"{' '.join(str(part) for part in first['loc'])}: {first['msg'].replace('Value error, ', '')}") from None
    document.title = body.title
    if content != document.content:
        document.content, document.status = content, "draft"
    document.updated_at = now()
    session.commit()
    return _detail(session, document, matcher)


@router.post("/documents/{document_id}/approve", response_model=DocumentDetail)
def approve(body: ApproveIn, document: WrittenDep, session: SessionDep, matcher: MatcherDep):
    detail = _detail(session, document, matcher)
    if detail["warnings"] and not body.accept_warnings:
        raise HTTPException(409, "Read the warnings first. Then approve it if everything in it is true.")
    if not document.content["name"]:
        raise HTTPException(409, "Add your name before you approve this")
    if document.status != "approved":
        document.status, document.updated_at = "approved", now()
        _record(session, document.job_uid, f"{NAMES[document.kind]} approved")
        session.commit()
    return _detail(session, document, matcher)


@router.get("/documents/{document_id}/export")
def download(document: WrittenDep, session: SessionDep, format: Literal["docx", "pdf"] = "docx"):
    if document.status != "approved":
        raise HTTPException(409, "This is still a draft. Approve it before you download it.")
    job = session.get(Job, document.job_uid) if document.job_uid else None
    data = (export.to_word if format == "docx" else export.to_pdf)(document.kind, document.content)
    name = export.file_name(document.kind, document.content, (job and job.company) or "", format)
    ascii_name = name.encode("ascii", "replace").decode().replace("?", "_")
    return Response(data, media_type=files.TYPES[f".{format}"], headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}", "X-Content-Type-Options": "nosniff"})


def _record(session, uid: str | None, text: str) -> None:
    """Note it on the application's timeline, if there is an application."""
    job = session.get(Job, uid) if uid else None
    if job and job.status in applications.STAGES:
        applications.record(session, job.uid, text)


def _summary(session, item: Document) -> dict:
    job = session.get(Job, item.job_uid) if item.job_uid else None
    return {**{name: getattr(item, name) for name in ("id", "kind", "title", "job_uid", "status", "file_name", "file_size", "written_by", "created_at", "updated_at")},
            "job_title": job.title if job else "", "company": (job and job.company) or ""}


def _detail(session, item: Document, matcher) -> dict:
    job = session.get(Job, item.job_uid) if item.job_uid else None
    warnings = writing.check_document(item.kind, item.content, job, matcher) if item.content and matcher.profile else []
    return {**_summary(session, item), "content": item.content, "text": item.extracted_text or "", "notes": item.notes, "warnings": warnings}
