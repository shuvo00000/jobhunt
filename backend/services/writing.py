"""Building a CV or a cover letter for one job, from the profile and nothing else.

Without AI, the wording is the person's own: this only chooses and orders. What the
advert asks for comes first. The AI writer in backend/ai/writer.py starts from here.
"""

from __future__ import annotations

import re
from datetime import date

from ..models import CandidateProfile, Job
from .grounding import borrowed, split_sentences, unsupported
from .matching import Matcher
from .requirements import REQUIRED
from .skills import canonical, skills_in

LEVEL_NAMES = {"school": "", "foundation": "Foundation degree", "bachelor": "Bachelor's degree", "master": "Master's degree", "doctorate": "Doctorate", "other": ""}

CLOSING = "I would welcome the chance to talk about the role. Thank you for your time."


def build_cv(job: Job, matcher: Matcher) -> dict:
    profile = matcher.profile
    wanted = _wanted(job, matcher)
    shown = list(dict.fromkeys([*profile.skills, *sorted(matcher.shown)]))

    def relevance(item) -> int:
        return -sum(wanted.get(name, 0) for name in {canonical(name) for name in item.skills} | skills_in(item.description))

    return {
        "name": profile.name, "contact": _contact(profile), "summary": profile.summary,
        "skills": sorted(shown, key=lambda name: -wanted.get(name, 0)),
        "projects": [{"title": item.name, "subtitle": ", ".join(sorted(item.skills, key=lambda name: -wanted.get(name, 0))), "link": item.url,
                      "points": points(item.description), "include": True} for item in sorted(profile.projects, key=relevance)],
        # Jobs stay in the order given, because a CV that is out of date order looks like it hides something.
        "employment": [{"title": f"{item.title}, {item.employer}", "subtitle": item.dates, "link": "", "points": points(item.description), "include": True}
                       for item in profile.employment],
        "education": [{"title": ", ".join(part for part in (_study(item), item.institution) if part), "link": "", "include": True,
                       "subtitle": ", ".join(str(part) for part in (item.grade, item.end_year) if part), "points": points(item.details)} for item in profile.education],
        "certifications": list(profile.certifications), "achievements": list(profile.achievements),
    }


def build_letter(job: Job, matcher: Matcher) -> dict:
    """A plain letter from the facts. It needs a personal touch, and says so in the notes."""
    from ..ai.job_review import find_points
    matches, _ = find_points(job, matcher)
    company = job.company or "your company"
    opening = f"I am applying for the {job.title} role at {company}."
    if matcher.profile.summary:
        opening += f" {matcher.profile.summary}"
    evidence = []
    for point in matches[:3]:
        kind, _, rest = point.fact.partition(": ")
        first = split_sentences(rest)[:2]
        if kind == "Project" and len(first) > 1:
            evidence.append(f"One example is my project, {first[0].rstrip('.')}: {first[1]}")
        elif kind == "Job" and len(first) > 1:
            evidence.append(f"I worked as {first[0].rstrip('.')}. {first[1]}")
    skills = [name for name in _wanted(job, matcher) if name in matcher.known][:5]
    middle = f"My skills include {_list(skills)}, which you ask for." if skills else ""
    middle = " ".join(part for part in (middle, *dict.fromkeys(evidence)) if part)
    return _letter(job, matcher.profile, [opening, middle, CLOSING])


def _letter(job: Job, profile: CandidateProfile, paragraphs: list) -> dict:
    today = date.today()
    return {"name": profile.name, "contact": _contact(profile), "date": f"{today.day} {today:%B %Y}", "employer": job.company or "",
            "greeting": "Dear Hiring Manager,", "body": "\n\n".join(part for part in paragraphs if part), "closing": "Yours faithfully,"}


def advice(job: Job, matcher: Matcher) -> list:
    """How to make this CV stronger for this job, without suggesting anything untrue."""
    result, tips = matcher.match(job), []
    profile = matcher.profile
    for item in result["skills"]:
        if item["level"] == REQUIRED and item["status"] != "have":
            names = " or ".join(item["skills"])
            near = f" {item['evidence'][0]}, so mention that instead." if item["evidence"] else ""
            tips.append(f"{names} is asked for and is not in your profile. Add it only if you have really used it.{near}")
        elif item["status"] == "have" and item["level"] == REQUIRED and not matcher.shown & set(item["matched"]):
            tips.append(f"{item['matched'][0]} is asked for, but no project or job in your profile shows it. If one of them used it, say so there.")
    plain = [item for item in (*profile.projects, *profile.employment) if item.description and not re.search(r"\d", item.description)]
    if plain:
        name = getattr(plain[0], "name", "") or plain[0].title
        tips.append(f"'{name}' has no numbers. If you can measure something, such as users, speed or time saved, add it.")
    if not profile.summary:
        tips.append("Write a two sentence summary in your profile. It is the first thing a recruiter reads.")
    if not profile.name or not profile.email:
        tips.append("Add your name and email to your profile, so they appear at the top.")
    return tips[:8]


def check_document(kind: str, content: dict, job: Job | None, matcher: Matcher) -> list:
    """Warnings about anything in the document that the profile does not support."""
    source = evidence(matcher.profile)
    if kind == "cv":
        texts = [("Summary", content["summary"])]
        texts += [(item["title"], point) for name in ("projects", "employment", "education") for item in content[name] if item["include"] for point in item["points"]]
        found = [f"Skills: {name} is not in your profile" for name in content["skills"] if canonical(name) not in matcher.known]
    else:
        # A letter may name what the employer uses, as long as it does not claim it.
        texts = [("Letter", sentence) for part in content["body"].split("\n") for sentence in split_sentences(part)]
        found = []
    about_job = f"{job.title}\n{job.company or ''}\n{job.location or ''}" if job else ""
    for place, text in texts:
        extra = f"{about_job}\n{job.description or ''}" if job and kind == "letter" and not claims(text) else about_job
        found += [f"{place}: {problem} is not in your profile" for problem in unsupported(text, f"{source}\n{extra}", matcher.known)]
        if kind == "letter" and job and claims(text) and len(taken := borrowed(text, f"{source}\n{about_job}", job.description or "")) > 1:
            found.append(f"{place}: \"{text[:120]}\" describes you with words from the advert ({', '.join(taken[:4])}). Check that it is true of you.")
    return list(dict.fromkeys(found))[:20]


def claims(sentence: str) -> bool:
    """Whether a sentence says something about the writer's own experience."""
    return bool(re.search(r"\b(?:my|I(?:'ve| have| am| was| built| used| wrote| worked| developed| know| led| created| designed)|I\w* \w+ed)\b", sentence))


def evidence(profile: CandidateProfile) -> str:
    """Everything the profile says, which is all that a document may claim."""
    parts = [profile.name, profile.summary, profile.work_authorisation, str(profile.years_experience or ""), *profile.skills, *profile.target_titles, *profile.locations,
             *profile.certifications, *profile.achievements]
    parts += [f"{item.institution} {LEVEL_NAMES[item.level]} {item.level} {item.subject} {item.grade} {item.end_year or ''} {item.details}" for item in profile.education]
    parts += [f"{item.title} {item.employer} {item.dates} {item.description} {' '.join(item.skills)}" for item in profile.employment]
    parts += [f"{item.name} {item.description} {' '.join(item.skills)}" for item in profile.projects]
    return "\n".join(part for part in parts if part)


def points(text: str) -> list:
    """One point per line, or per sentence when it was written as a paragraph."""
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return lines if len(lines) > 1 else split_sentences(text)


def _wanted(job: Job, matcher: Matcher) -> dict:
    """Skills named in the advert, the most important first."""
    weight = {"required": 3, "optional": 2, "mentioned": 1}
    found: dict = {}
    for item in matcher.requirements(job).skills:
        for name in item.skills:
            found[name] = max(found.get(name, 0), weight[item.level])
    return dict(sorted(found.items(), key=lambda item: -item[1]))


def _contact(profile: CandidateProfile) -> list:
    return [item for item in (profile.email, profile.phone, profile.website, profile.locations[0] if profile.locations else "") if item]


def _study(item) -> str:
    level = LEVEL_NAMES[item.level]
    return f"{level} in {item.subject}" if level and item.subject else level or item.subject


def _list(names: list) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
