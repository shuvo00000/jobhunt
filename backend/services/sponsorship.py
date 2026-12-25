"""Presenting the engine's sponsorship result with its evidence and its limits."""

from __future__ import annotations

import re
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from jobhunt_core import register, rules, sources
from jobhunt_core.config import env
from jobhunt_core.net import RequestFailed
from jobhunt_core.storage import now
from jobhunt_core.text import sentences

from ..models import Job

ADVERT = {
    rules.OFFERS: ("Sponsorship explicitly offered", "high"),
    rules.REFUSES: ("Sponsorship explicitly unavailable", "high"),
    rules.DOUBTFUL: ("Sponsorship unclear: restrictive or contradictory wording", "low"),
    rules.UNCLEAR: ("Sponsorship not mentioned", "low"),
}
REGISTER = {
    register.LICENSED: "Employer found on the sponsor register",
    register.SIMILAR: "No exact match on the register, but similar names exist",
    register.NOT_FOUND: "Employer not found on the sponsor register",
    register.AGENCY: "This is a recruiter, so the register says nothing about the real employer",
    register.UNKNOWN: "Not checked against the sponsor register",
}


RIGHT_TO_WORK = re.compile(r"\bright\s+to\s+work\b|\b(?:eligible|authori[sz]ed|permitted)\s+to\s+work\s+in\s+the\s+u\.?k", re.I)


class RegisterFile:
    """The Home Office register, loaded once and again only when the file changes."""

    def __init__(self, path: Path):
        self.path, self._loaded, self._stamp, self._lock = path, None, None, threading.Lock()

    def load(self):
        with self._lock:
            stamp = self.path.stat().st_mtime if self.path.exists() else None
            if stamp != self._stamp:
                self._loaded, self._stamp = register.Register.load(self.path), stamp
            return self._loaded

    def refresh(self) -> str:
        with self._lock:
            return register.refresh(self.path)

    def downloaded_at(self) -> str | None:
        if not self.path.exists():
            return None
        return datetime.fromtimestamp(self.path.stat().st_mtime).isoformat(timespec="seconds")


def explain(job: Job) -> dict:
    status = job.sponsorship or ""
    label, confidence = ADVERT.get(status, ("Advert not analysed yet", "none"))
    cautions = []
    if not job.full_text:
        cautions.append("Only the start of this advert was available. The full page may say more.")
        confidence = "medium" if confidence == "high" else confidence
    if status == rules.UNCLEAR:
        cautions.append("Not being mentioned does not mean sponsorship is unavailable. Ask the employer.")
    if job.licence == register.LICENSED:
        cautions.append("A licence means the employer can sponsor. It does not mean it will for this role.")
    if job.licence == register.NOT_FOUND:
        cautions.append("The employer may be registered under a different legal name.")
    right_to_work = next((sentence for sentence in sentences(job.description or "")
                          if rules.UNRESTRICTED.search(sentence) or RIGHT_TO_WORK.search(sentence)), "")
    if right_to_work and status == rules.UNCLEAR:
        cautions.append("Asking for the right to work is standard, and a sponsored visa provides it. Check whether they would sponsor one.")
    return {
        "status": status, "label": label, "evidence": job.sponsorship_note or "", "confidence": confidence,
        "licence": job.licence or "", "licence_label": REGISTER.get(job.licence or "", REGISTER[""]),
        "licence_names": job.licence_name or "", "right_to_work": right_to_work[:400], "cautions": cautions,
        "sources": ["Advert text"] + (["Home Office register of licensed sponsors: Workers"] if job.licence else []),
        "checked_at": job.sponsorship_checked_at or job.first_seen,
    }


def recheck(session: Session, job: Job, register_file: RegisterFile) -> list:
    """Read the advert and look up the employer again. Returns any problems."""
    problems = []
    data = {"uid": job.uid, "source": job.source, "title": job.title, "company": job.company or "",
            "description": job.description or "", "full_text": bool(job.full_text)}
    if job.source == "reed" and not job.full_text and env("REED_API_KEY"):
        try:
            sources.add_full_text(data)
        except RequestFailed as error:
            problems.append(f"Reed: {error}")
    rules.label_sponsorship(data)
    problem = register_file.refresh()
    problems += [problem] if problem else []
    register.label_licence(data, register_file.load())
    if data["description"] != job.description:
        job.enriched_at = None
    for name in ("description", "full_text", "sponsorship", "sponsorship_note", "licence", "licence_name"):
        setattr(job, name, int(data[name]) if name == "full_text" else data[name])
    job.sponsorship_checked_at = now()
    session.commit()
    return problems
