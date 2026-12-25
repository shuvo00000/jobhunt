"""Turning a database row into what the API returns."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..ai import job_review
from ..models import Job
from .matching import Matcher
from .sponsorship import explain


def summary(job: Job, matcher: Matcher) -> dict:
    url = job.url or ""
    return {
        "uid": job.uid, "source": job.source, "title": job.title, "company": job.company or "",
        "location": job.location or "", "posted": job.posted or "", "closes": job.closes or "",
        # This came from outside, so never pass on something like javascript:
        "url": url if url.lower().startswith(("http://", "https://")) else "",
        "salary": job.salary or "", "status": job.status, "saved": bool(job.saved_at), "first_seen": job.first_seen,
        "level": job.level or "", "work_mode": job.work_mode or "", "employment_type": job.employment_type or "",
        "sponsorship": job.sponsorship or "", "licence": job.licence or "", "full_text": bool(job.full_text),
        "hidden_reason": (job.verdict or "") if job.status == "filtered" else "", "match": matcher.match(job),
    }


def detail(session: Session, job: Job, matcher: Matcher) -> dict:
    asked = matcher.requirements(job)
    return {**summary(job, matcher),
            "asks": {"duties": asked.duties, "soft_skills": asked.soft_skills, "graduation": asked.graduation,
                     "education": asked.degree.sentence if asked.degree else ""},
            "ai_review": job_review.latest(session, job, matcher), "description": job.description or "", "last_seen_at": job.last_seen_at,
            "sponsorship_detail": explain(job), "ai_score": job.score,
            "ai_verdict": (job.verdict or "") if job.score else ""}
