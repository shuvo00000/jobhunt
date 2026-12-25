"""Suitability, worked out with plain rules so that every point can be explained.

Each part is scored from 0 to 1, or left out when the advert or the profile does
not say enough. The total is the weighted average of the parts that could be
judged, and `coverage` says how much of the full weight that was.

AI never changes this score. It adds a written review next to it (see backend/ai).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core import register, rules

from ..models import CandidateProfile, Job, OWNER
from .requirements import LEVELS, MENTIONED, OPTIONAL, REQUIRED, Requirement, Requirements, read_requirements
from .skills import PATTERNS, canonical, related, skills_in

WEIGHTS = {"skills": 35, "role": 15, "projects": 10, "education": 10, "experience": 10, "sponsorship": 10, "location": 5, "wording": 5}
LABELS = {"skills": "Technical skills", "role": "Role title", "projects": "Projects and work", "education": "Education",
          "experience": "Experience", "sponsorship": "Sponsorship", "location": "Location", "wording": "Overall wording"}
IMPORTANCE = {REQUIRED: 1.0, OPTIONAL: 0.4, MENTIONED: 0.25}
RELATED_CREDIT = 0.5
FULL_LIST = 3  # with less than this much to go on, the skills score is held towards the middle
MIN_COVERAGE = 50  # below this a number would be a guess
BLOCKED_CAP = 20
FIELD_WORDS = {
    "computing": r"comput|software|informatic|information|cyber|data|artificial|machine learning|\bIT\b", "engineering": r"engineer|electronic|electrical|mechatronic|robotic",
    "mathematics": r"math|statistic", "science": r"physic|chemi|biolog|science", "business": r"business|econom|financ|account|management",
}
SAME_WORD = {"graduate": "entry", "grad": "entry", "junior": "entry", "jr": "entry", "trainee": "entry", "associate": "entry",
             "developer": "engineer", "programmer": "engineer", "engineering": "engineer", "development": "engineer"}


@dataclass
class Part:
    key: str
    value: float | None
    detail: str


class Matcher:
    """One candidate, ready to be compared with any number of jobs."""

    def __init__(self, profile: CandidateProfile | None, ranks: dict | None = None):
        self.profile, self.ranks = profile, ranks or {}
        self.experiences = _experiences(profile) if profile else []
        self.evidence = _evidence(profile, self.experiences) if profile else {}
        self.known = set(self.evidence)
        self.shown = {name for _, names in self.experiences for name in names}
        self.extra = tuple(sorted(name for name in self.known if name not in PATTERNS))

    @property
    def ready(self) -> bool:
        return bool(self.known)

    def requirements(self, job: Job) -> Requirements:
        return read_requirements(job.title, job.description or "", self.extra)

    def match(self, job: Job) -> dict | None:
        """Return the full explanation, or None when there is no profile to compare with."""
        if not self.ready:
            return None
        asked = self.requirements(job)
        skills = [self.judge(item) for item in asked.skills]
        blockers: list = []
        parts = [self._skills(asked, skills), self._role(job), self._projects(asked), self._education(asked), self._experience(job, blockers),
                 self._sponsorship(job, blockers), self._location(job), self._wording(job)]
        judged = [part for part in parts if part.value is not None]
        coverage = sum(WEIGHTS[part.key] for part in judged)
        score = None
        if coverage >= MIN_COVERAGE:
            score = round(100 * sum(WEIGHTS[part.key] * part.value for part in judged) / coverage)
            if blockers:
                score = min(score, BLOCKED_CAP)
        return {
            "score": score, "coverage": coverage, "blockers": blockers, "why": _why(skills, judged, blockers),
            "parts": [{"key": part.key, "label": LABELS[part.key], "weight": WEIGHTS[part.key],
                       "score": None if part.value is None else round(part.value * 100), "detail": part.detail} for part in parts],
            "skills": skills, "separated": asked.separated, "partial_text": not job.full_text,
        }

    def judge(self, item: Requirement) -> dict:
        """Whether the candidate has, nearly has, or lacks one requirement, and where that shows."""
        have = [name for name in item.skills if name in self.known]
        close = [(name, near) for name in item.skills if (near := related(name, self.known))]
        if have:
            status, evidence = "have", list(dict.fromkeys(place for name in have for place in self.evidence[name]))
        elif close:
            status, evidence = "related", [f"You know {close[0][1]}, which is close to {close[0][0]}"]
        else:
            status, evidence = "missing", []
        return {"skills": list(item.skills), "matched": have, "level": item.level, "status": status, "evidence": evidence, "sentence": item.sentence}

    def _skills(self, asked: Requirements, skills: list) -> Part:
        if not skills:
            return Part("skills", None, "The advert names no technical skill that JobHunt recognises.")
        credit = {"have": 1.0, "related": RELATED_CREDIT, "missing": 0.0}
        total = sum(IMPORTANCE[item["level"]] for item in skills)
        earned = sum(IMPORTANCE[item["level"]] * credit[item["status"]] for item in skills)
        required = [item for item in skills if item["level"] == REQUIRED]
        others = [item for item in skills if item["level"] != REQUIRED]
        count = lambda items, status: sum(item["status"] == status for item in items)  # noqa: E731
        said = "asked for" if asked.separated else "named (the advert does not say which matter most)"
        detail = f"You have {count(required, 'have')} of {len(required)} {said}" if required else "Nothing is firmly required"
        if others:
            detail += f", and {count(others, 'have')} of {len(others)} that are optional or only mentioned"
        close = count(skills, "related")
        detail += "." + (f" {close} more {'is' if close == 1 else 'are'} close to something you know, for half credit." if close else "")
        if total < FULL_LIST:
            detail += " The advert names few skills, so this is held towards the middle."
            earned, total = earned + (FULL_LIST - total) / 2, FULL_LIST
        return Part("skills", earned / total, detail)

    def _projects(self, asked: Requirements) -> Part:
        if not self.experiences:
            return Part("projects", None, "Add projects or jobs to your profile to show your skills in use.")
        if not asked.skills:
            return Part("projects", None, "The advert names no technical skill to look for in your projects.")
        total = sum(IMPORTANCE[item.level] for item in asked.skills)
        shown = sum(IMPORTANCE[item.level] for item in asked.skills if self.shown & set(item.skills))
        wanted = {name for item in asked.skills for name in item.skills}
        best = sorted(((label, sorted(found & wanted)) for label, found in self.experiences), key=lambda item: -len(item[1]))
        best = [f"{label} ({', '.join(names)})" for label, names in best[:2] if names]
        if not best:
            return Part("projects", 0, "None of your projects or jobs shows a skill from this advert.")
        return Part("projects", shown / total, f"Most relevant: {'; '.join(best)}.")

    def _role(self, job: Job) -> Part:
        if not self.profile.target_titles:
            return Part("role", None, "Add target job titles to your profile to compare them.")
        title = _words(job.title)
        share, best = max(((len(_words(target) & title) / (len(_words(target)) or 1), target)
                           for target in self.profile.target_titles), key=lambda item: item[0])
        if not share:
            return Part("role", 0, "The title does not resemble any of your target titles.")
        return Part("role", share, f"Closest to your target '{best}' ({share:.0%} of its words match).")

    def _education(self, asked: Requirements) -> Part:
        degree, mine = asked.degree, [item for item in self.profile.education if item.level in LEVELS]
        note = f" It also says: \"{asked.graduation}\"" if asked.graduation else ""
        if not degree:
            return Part("education", None, f"No education requirement was found.{note}")
        quote = f"\"{degree.sentence}\"{note}"
        if not mine:
            return Part("education", None, f"Add your education to compare it. {quote}")
        best = max(mine, key=lambda item: LEVELS.index(item.level))
        described = f"{best.level.capitalize()} in {best.subject}" if best.subject else best.level.capitalize()
        if LEVELS.index(best.level) < LEVELS.index(degree.level):
            if degree.or_experience:
                return Part("education", 0.5, f"Asks for a {degree.level} level, or equivalent experience. You have: {described}. {quote}")
            return Part("education", 0.2, f"Asks for a {degree.level} level. You have: {described}. {quote}")
        value, detail = 1.0, f"Your {described} meets the level asked for."
        fits = not degree.fields or any(re.search(FIELD_WORDS[name], item.subject, re.I) for name in degree.fields for item in mine)
        if best.subject and not fits:
            value, detail = (0.7 if degree.open_field else 0.5), f"Your {described} meets the level, but the subject is not one it names."
        if degree.needs_2_1 and re.search(r"2[:.]2|lower second|third|pass", best.grade, re.I):
            value, detail = min(value, 0.4), f"{detail} It asks for a 2:1 and you have {best.grade}."
        return Part("education", value, f"{detail} {quote}")

    def _experience(self, job: Job, blockers: list) -> Part:
        years, sentence = _years(job.description or "")
        mine = self.profile.years_experience
        if years and mine is not None:
            gap = years - mine
            if gap >= 4:
                blockers.append(f"Asks for {years} years of experience. You have {mine}.")
            return Part("experience", min(1, max(0, 1 - gap / 4)), f"Asks for {years} years and you have {mine}. \"{sentence}\"")
        if job.level == "senior" and (mine or 0) < 4:
            return Part("experience", 0, "The title suggests a senior role.")
        if job.level in {"graduate", "junior", "entry", "internship"}:
            return Part("experience", 1, f"Advertised at {job.level} level, with no higher number of years found.")
        if years:
            return Part("experience", None, f"Asks for {years} years. Add your own years to compare. \"{sentence}\"")
        return Part("experience", None, "The advert does not state a number of years or a level.")

    def _sponsorship(self, job: Job, blockers: list) -> Part:
        if not self.profile.needs_sponsorship:
            return Part("sponsorship", None, "You do not need sponsorship, so this is left out.")
        if job.sponsorship == rules.OFFERS:
            return Part("sponsorship", 1, "The advert offers sponsorship.")
        if job.sponsorship == rules.REFUSES:
            blockers.append("The advert says sponsorship is not available.")
            return Part("sponsorship", 0, "The advert says sponsorship is not available.")
        if job.sponsorship == rules.DOUBTFUL:
            return Part("sponsorship", 0.2, "The wording is restrictive or contradictory. Read it before applying.")
        value, detail = {
            register.LICENSED: (0.6, "the employer is on the sponsor register, so it is possible"),
            register.SIMILAR: (0.4, "a similar name is on the sponsor register"),
            register.AGENCY: (0.4, "this is a recruiter, so the real employer is unknown"),
            register.NOT_FOUND: (0.2, "the employer was not found on the sponsor register under this name"),
        }.get(job.licence or "", (None, "the employer has not been checked against the register"))
        return Part("sponsorship", value, f"The advert does not mention sponsorship, and {detail}.")

    def _location(self, job: Job) -> Part:
        if job.work_mode == "remote":
            return Part("location", 1, "Remote role. Check that it can be done from where you live.")
        if not self.profile.locations or not job.location:
            return Part("location", None, "A preferred location or the job's location is missing.")
        for place in self.profile.locations:
            if rules.contains_word(place, job.location):
                return Part("location", 1, f"{job.location} matches your preferred location '{place}'.")
        return Part("location", 0, f"{job.location} is not one of your preferred locations.")

    def _wording(self, job: Job) -> Part:
        rank = self.ranks.get(job.uid)
        if rank is None:
            return Part("wording", None, "Needs a fuller profile and at least 20 adverts to compare with.")
        return Part("wording", rank, f"Its wording is closer to your profile than {rank:.0%} of the adverts found.")


@lru_cache(maxsize=8192)
def _years(description: str) -> tuple:
    return rules.years_required(description)


def read_ahead(session: Session) -> list:
    """Every advert that a page may score, with what is needed to read it. Pass the result to `warm`."""
    extra = Matcher(session.get(CandidateProfile, OWNER)).extra
    return [(title, description or "", extra) for title, description in session.execute(
        select(Job.title, Job.description).where(Job.status.not_in(["filtered", "archived"])).order_by(Job.first_seen.desc()).limit(4000))]


def warm(adverts: list) -> None:
    """Read adverts before anyone asks, so that the first page is quick. The results stay in memory."""
    for title, description, extra in adverts:
        read_requirements(title, description, extra)
        _years(description)
        time.sleep(0.005)  # let requests go first


def _experiences(profile: CandidateProfile) -> list:
    """Each project and job, with the skills it shows."""
    items = [(item.name, item) for item in profile.projects]
    items += [(f"{item.title} at {item.employer}", item) for item in profile.employment]
    return [(label, {canonical(name) for name in item.skills} | skills_in(f"{label}\n{item.description}")) for label, item in items]


def _evidence(profile: CandidateProfile, experiences: list) -> dict:
    places: dict = {name: ["Your skill list"] for name in profile.skills}
    for label, names in experiences:
        for name in names:
            places.setdefault(name, []).append(label)
    studied = [(f"Your {item.level} studies" if item.level in LEVELS else "Your studies", f"{item.subject}\n{item.details}") for item in profile.education]
    for label, text in studied + [(item, item) for item in profile.certifications]:
        for name in skills_in(text):
            places.setdefault(name, []).append(label)
    return places


def _why(skills: list, judged: list, blockers: list) -> str:
    """One line for a list of jobs: the best reason to look, and the main gap."""
    if blockers:
        return blockers[0]
    have = [name for item in skills if item["status"] == "have" for name in item["matched"]][:3]
    gaps = [item["skills"][0] for item in skills if item["status"] == "missing" and item["level"] == REQUIRED and len(item["skills"]) == 1][:2]
    good = [part.detail for part in judged if part.key == "role" and part.value >= 0.6]
    lines = [f"You have {', '.join(have)}." if have else "", good[0] if good and not have else "", f"Main gap: {' and '.join(gaps)}." if gaps else ""]
    return " ".join(line for line in lines if line)


def _words(title: str) -> set:
    return {SAME_WORD.get(word, word) for word in re.findall(r"[a-z0-9+#.]+", title.lower())} - {"and", "of", "the", "in", "a"}
