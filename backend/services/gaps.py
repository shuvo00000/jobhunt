"""Which skills to learn next, counted from the jobs that already suit the candidate."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Job
from .applications import STAGES
from .matching import IMPORTANCE, Matcher
from .requirements import REQUIRED
from .skills import related

GOOD_ENOUGH = 50  # a gap only matters in a job worth applying for
SHOWN = 12


def find_gaps(session: Session, matcher: Matcher) -> dict:
    jobs = session.scalars(select(Job).where(or_(Job.status.in_(["new", *STAGES]), Job.saved_at.is_not(None))))
    considered, gaps, strengths = 0, {}, {}
    for job in jobs:
        result = matcher.match(job)
        chosen = job.saved_at or job.status in STAGES
        if not result or result["blockers"] or not (chosen or (result["score"] or 0) >= GOOD_ENOUGH):
            continue
        considered += 1
        for item in result["skills"]:
            if item["status"] == "have":
                for name in item["matched"]:
                    strengths[name] = strengths.get(name, 0) + 1
                continue
            for name in item["skills"]:
                entry = gaps.setdefault(name, {"skill": name, "required": 0, "other": 0, "value": 0.0, "jobs": []})
                entry["required" if item["level"] == REQUIRED else "other"] += 1
                # Any one of a choice will do, so each still counts in full. Related knowledge leaves less to gain.
                entry["value"] += IMPORTANCE[item["level"]] * (0.5 if item["status"] == "related" else 1)
                entry["jobs"].append({"uid": job.uid, "title": job.title, "company": job.company or ""})
    ranked = sorted(gaps.values(), key=lambda entry: (-entry["value"], entry["skill"]))[:SHOWN]
    for entry in ranked:
        entry["reason"] = _reason(entry, considered, matcher)
        entry["jobs"] = entry["jobs"][:3]
    top = sorted(strengths.items(), key=lambda item: (-item[1], item[0]))[:SHOWN]
    return {"considered": considered, "gaps": ranked,
            "strengths": [{"skill": name, "jobs": count, "shown": name in matcher.shown} for name, count in top]}


def _reason(entry: dict, considered: int, matcher: Matcher) -> str:
    total = entry["required"] + entry["other"]
    text = f"Named in {total} of your {considered} suitable jobs"
    text += f", and asked for in {entry['required']}." if entry["required"] else ", but never as a firm requirement."
    near = related(entry["skill"], matcher.known)
    return text + (f" You already know {near}, so this should be a shorter step." if near else "")
