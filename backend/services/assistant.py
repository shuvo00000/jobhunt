"""The assistant: understanding a request, using a tool, and answering from its result.

Most requests are recognised by rules, which is instant and works without a model.
A model is asked only when the rules do not recognise something: to pick a tool, or
to answer an open question. Text about your data always comes from the data.

The assistant cannot change anything by itself. It offers an action, and `perform`
does it after you confirm. So it can never say that it did something it did not do.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import quote, urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core.register import tidy

from ..models import Conversation, Job, JobSearch
from . import dashboard, gaps, job_search, strategy
from .applications import STAGES
from .job_search import Filters
from .matching import Matcher
from .skills import PATTERNS, canonical, skills_in
from .sponsorship import explain

SHOWN = 5


@dataclass
class Reply:
    text: str
    tool: str = ""
    cards: list = field(default_factory=list)
    action: dict | None = None
    written_by: str = "rules"


@dataclass
class Turn:
    """One message, with everything needed to answer it."""
    session: Session
    conversation: Conversation
    matcher: Matcher
    text: str
    job: Job | None  # the job it is about, if there is one
    model: str = ""  # the name of the model that could help, or an empty string


# --- the tools

def search_jobs(turn: Turn) -> Reply:
    """Find jobs that are already in JobHunt"""
    filters, words = read_search(turn.text, turn.session)
    filters.sort = "match" if turn.matcher.ready else "newest"
    found = job_search.find(turn.session, turn.matcher, filters, 1, SHOWN)
    if not found["total"] and filters.title:  # not in the title, so look in the advert
        filters.title, filters.q = "", filters.title
        found = job_search.find(turn.session, turn.matcher, filters, 1, SHOWN)
    looked_for = f" {', '.join(words)}" if words else ""
    if not found["total"]:
        return Reply(f"None of the jobs you have not reviewed yet fits{looked_for or ' that'}. I only look at jobs that JobHunt has already found. I can search the job boards now, if you like.",
                     "search_jobs", action=_board_search(turn.session))
    total = found["total"]
    link = {name: value for name, value in {"q": filters.title or filters.q, "level": filters.level, "location": filters.location, "skill": filters.skill, "sponsorship": filters.sponsorship,
                                           "work_mode": filters.work_mode, "salary_min": filters.salary_min, "days": filters.days, "sort": filters.sort}.items() if value}
    _remember(turn.conversation, found["items"])
    return Reply(f"{total} {'job' if total == 1 else 'jobs'}{f' found:{looked_for}' if words else ' to review'}." + (f" These are the best {SHOWN} matches." if total > SHOWN and turn.matcher.ready else ""),
                 "search_jobs", [_jobs(found["items"]), {"type": "link", "label": "Open this list in Discover", "to": f"/jobs?{urlencode(link)}"}])


def analyse_job(turn: Turn) -> Reply:
    """Explain how one job compares with your profile"""
    if not turn.matcher.ready:
        return _needs_profile("analyse_job")
    result = turn.matcher.match(turn.job)
    if result["score"] is None:
        opening = f"There is too little information to score {_name(turn.job)} fairly."
    else:
        opening = f"{_name(turn.job)} is {'an' if str(result['score'])[0] == '8' or result['score'] in (11, 18) else 'a'} {result['score']}% match."
    judged = [part for part in result["parts"] if part["score"] is not None]
    strong = [f"{part['label']} ({part['score']}%): {part['detail']}" for part in sorted(judged, key=lambda part: -part["score"] * part["weight"]) if part["score"] >= 60][:3]
    weak = [f"{part['label']} ({part['score']}%): {part['detail']}" for part in sorted(judged, key=lambda part: part["score"]) if part["score"] < 60][:2]
    cards = [_items("In its favour", strong)] if strong else []
    cards += [_items("Against it", [*result["blockers"], *weak])] if weak or result["blockers"] else []
    return Reply(opening, "analyse_job", [*cards, _open(turn.job)])


def missing_skills(turn: Turn) -> Reply:
    """Find the skills you lack, for one job or for all suitable jobs"""
    if not turn.matcher.ready:
        return _needs_profile("missing_skills")
    if turn.job:
        lacking = [item for item in turn.matcher.match(turn.job)["skills"] if item["status"] != "have"]
        if not lacking:
            return Reply(f"Your profile covers every skill that {_name(turn.job)} names.", "missing_skills", [_open(turn.job)])
        return Reply(f"For {_name(turn.job)}:", "missing_skills",
                     [_items("Not in your profile", [_lacking(item) for item in lacking[:8]]), _open(turn.job)])
    found = gaps.find_gaps(turn.session, turn.matcher)
    if not found["gaps"]:
        return Reply("I found no gaps yet. Either no stored job suits you, or your profile covers everything they name.", "missing_skills")
    return Reply(f"Counted from the {found['considered']} jobs that suit you:", "missing_skills",
                 [_items("Learn next", [f"{item['skill']}: {item['reason']}" for item in found["gaps"][:5]]), {"type": "link", "label": "Open Skill Gaps", "to": "/skills"}])


def check_sponsorship(turn: Turn) -> Reply:
    """Say what is known about visa sponsorship for one job"""
    detail = explain(turn.job)
    lines = [f"\"{detail['evidence']}\""] if detail["evidence"] else []
    lines += [detail["licence_label"] + (f" ({detail['licence_names']})" if detail["licence_names"] else "")]
    lines += [f"The advert says: \"{detail['right_to_work']}\""] if detail["right_to_work"] else []
    return Reply(f"{_name(turn.job)}: {detail['label'][0].lower() + detail['label'][1:]}.", "check_sponsorship", [_items("What this is based on", lines), _items("Keep in mind", detail["cautions"]), _open(turn.job)])


def follow_ups(turn: Turn) -> Reply:
    """List what is overdue, silent or coming up"""
    data = dashboard.build(turn.session)
    late = [f"{item['title']}{_at(item['company'])}: {item['text']}" for item in data["attention"]]
    soon = [f"{item['title']}{_at(item['company'])}: {item['text']}, {item['date'][:10]}" for item in data["upcoming"]]
    if not late and not soon:
        return Reply("Nothing needs following up, and nothing is due in the next two weeks.", "follow_ups")
    _remember(turn.conversation, [*data["attention"], *data["upcoming"]])
    return Reply(f"{len(late)} {'needs' if len(late) == 1 else 'need'} attention now, and {len(soon)} {'is' if len(soon) == 1 else 'are'} coming up.", "follow_ups",
                 [card for card in (_items("Now", late), _items("Next two weeks", soon)) if card["items"]])


def application_history(turn: Turn) -> Reply:
    """List your applications by stage"""
    wanted = next((stage for stage in STAGES if re.search(rf"\b{stage[:9]}", turn.text, re.I)), "")
    jobs = turn.session.scalars(select(Job).where(Job.status.in_([wanted] if wanted else STAGES)).order_by(Job.updated_at.desc())).all()
    if not jobs:
        return Reply(f"You have no {f'applications at the {wanted} stage' if wanted else 'applications'} yet.", "application_history")
    _remember(turn.conversation, [{"uid": job.uid} for job in jobs[:10]])
    return Reply(f"{len(jobs)} {'application' if len(jobs) == 1 else 'applications'}{f' at the {wanted} stage' if wanted else ''}:", "application_history",
                 [{"type": "jobs", "jobs": [_short(job, turn.matcher) for job in jobs[:10]]}, {"type": "link", "label": "Open Applications", "to": "/applications"}])


def outcomes(turn: Turn) -> Reply:
    """Count how your applications went, and what that suggests"""
    results = strategy.outcomes(turn.session, turn.matcher)
    if not results["applications"]:
        return Reply("You have not sent an application yet, so there is nothing to analyse.", "outcomes")
    tips = [f"{item['title']}. {item['reason']}" for item in strategy.advice(results, strategy.practice(turn.session))]
    text = f"{results['applications']} sent, {results['replies']} with a reply, {results['interviews']} reached an interview, {results['offers']} led to an offer."
    text += f" Replies took {results['reply_days']} days, typically." if results["reply_days"] is not None else ""
    return Reply(text, "outcomes", [*([_items("What this suggests", tips)] if tips else []), {"type": "link", "label": "Open Analytics", "to": "/analytics"}])


def week_plan(turn: Turn) -> Reply:
    """Say what matters most this week"""
    found = strategy.priorities(turn.session, turn.matcher)
    if not found:
        return Reply("Nothing is pressing. Keep looking at new matches.", "week_plan")
    return Reply("In this order:", "week_plan", [{"type": "list", "title": "", "items": [{"text": f"{item['title']}. {item['reason']}", "to": item["link"]} for item in found]}])


def my_profile(turn: Turn) -> Reply:
    """Sum up your profile"""
    profile = turn.matcher.profile
    if not profile:
        return _needs_profile("my_profile")
    lines = [f"Skills: {', '.join(profile.skills) or 'none yet'}", f"Looking for: {', '.join(profile.target_titles) or 'not set'}", f"Where: {', '.join(profile.locations) or 'not set'}",
             f"{len(profile.projects)} projects, {len(profile.employment)} jobs, {len(profile.education)} courses of study", f"Sponsorship: {'needed' if profile.needs_sponsorship else 'not needed'}"]
    return Reply("This is what I know about you:", "my_profile", [_items("", lines), {"type": "link", "label": "Edit my profile", "to": "/profile"}])


def draft_document(turn: Turn) -> Reply:
    """Offer to draft a CV or cover letter"""
    if not turn.matcher.ready:
        return _needs_profile("draft_document")
    kind = "letter" if re.search(r"letter", turn.text, re.I) else "cv"
    name = "cover letter" if kind == "letter" else "CV"
    wording = f" {turn.model} will improve the wording, which takes about a minute." if turn.model else " It will use your own words."
    return Reply(f"I can draft a {name} for {_name(turn.job)} from your profile.{wording} It stays a draft until you approve it.", "draft_document",
                 action=_action("draft", f"Draft the {name}", uid=turn.job.uid, document=kind))


def prepare_interview(turn: Turn) -> Reply:
    """Get ready for an interview"""
    if not turn.matcher.ready:
        return _needs_profile("prepare_interview")
    from .interviews import overview
    data = overview(turn.job, turn.matcher)
    cards = [_items("Be ready to talk about", [f"{item['skill']}{'' if item['status'] == 'have' else ' (not in your profile, so prepare an honest answer)'}" for item in data["topics"][:6]])] if data["topics"] else []
    cards += [_items("Projects to bring up", [f"{item['name']}: shows {', '.join(item['skills'])}" for item in data["projects"]])] if data["projects"] else []
    cards.append(_items("Ask them", data["ask_them"]))
    return Reply(f"For {_name(turn.job)}:", "prepare_interview", cards, _action("practice", "Start a practice interview", uid=turn.job.uid))


def update_stage(turn: Turn) -> Reply:
    """Offer to move an application to another stage"""
    stage = _stage(turn.text)
    if not stage:
        return Reply(f"Which stage should {_name(turn.job)} move to? You can say: {', '.join(STAGES)}.", "update_stage")
    if turn.job.status == stage:
        return Reply(f"{_name(turn.job)} is already at the {stage} stage.", "update_stage")
    return Reply(f"Move {_name(turn.job)} to {stage}?", "update_stage", action=_action("stage", f"Move to {stage}", uid=turn.job.uid, stage=stage))


def plan_follow_up(turn: Turn) -> Reply:
    """Offer to plan a reminder"""
    if turn.job.status not in STAGES:
        return Reply(f"{_name(turn.job)} is not in your applications yet, so I cannot plan a reminder for it.", "plan_follow_up", [_open(turn.job)])
    due = read_day(turn.text) or date.today() + timedelta(days=7)
    note = re.sub(r"^(?:please |can you |could you )?(?:remind me|set a reminder|create a follow[\s-]up|plan a follow[\s-]up)\b\s*", "", turn.text, flags=re.I).strip(" .?!")
    note = note[0].upper() + note[1:] if len(note) > 8 else f"Follow up with {turn.job.company or 'the employer'}"
    return Reply(f"Plan this for {due:%A} {due.day} {due:%B} on {_name(turn.job)}? \"{note[:200]}\"", "plan_follow_up",
                 action=_action("follow_up", "Plan it", uid=turn.job.uid, due_on=due.isoformat(), note=note[:200]))


def search_boards(turn: Turn) -> Reply:
    """Offer to search the job boards for new jobs"""
    action = _board_search(turn.session)
    if not action:
        return Reply("Your search has no source it can use yet. Add a company board to it on the Discover page.", "search_boards", [{"type": "link", "label": "Open Discover", "to": "/jobs"}])
    return Reply("I can search the job boards now. New jobs are checked and scored too, and the best ones are suggested to you.", "search_boards", action=action)


def i_never_send(_turn: Turn) -> Reply:
    """Say that applying and sending are left to you"""
    return Reply("No. I never apply for a job, send an email or contact anyone. You do that yourself. I can draft the CV and the letter, and note that you applied.", "i_never_send")


def what_i_can_do(_turn: Turn) -> Reply:
    """Explain what the assistant can do"""
    return Reply("I work with what is in JobHunt. For example, you can ask:", "what_i_can_do", [{"type": "suggestions", "items": EXAMPLES}])


EXAMPLES = ["Find graduate software jobs in London", "Which jobs are my strongest matches?", "Find jobs that offer visa sponsorship", "Which skills am I missing?", "Which applications need following up?",
            "Analyse my application outcomes", "What should I focus on this week?"]
TOOLS: dict[str, Callable] = {tool.__name__: tool for tool in (search_jobs, analyse_job, missing_skills, check_sponsorship, follow_ups, application_history, outcomes, week_plan, my_profile, draft_document,
                                                               prepare_interview, update_stage, plan_follow_up, search_boards, i_never_send, what_i_can_do)}
ABOUT_ONE_JOB = {"analyse_job", "check_sponsorship", "draft_document", "prepare_interview", "update_stage", "plan_follow_up"}


# --- understanding

STAGE_WORDS = {"shortlisted": r"shortlist\w*", "preparing": r"preparing", "applied": r"applied|sent|submitted", "assessment": r"assessment|online test|coding test", "interview": r"interview\w*",
               "offer": r"offer(?:ed)?", "rejected": r"reject\w*|turned (?:me )?down|unsuccessful|didn'?t get", "withdrawn": r"withdr\w+"}
RULES = [  # the first one that fits is used
    ("what_i_can_do", r"^(?:hi|hello|hey|help|thanks?|thank you)\b[\s\w]{0,12}[!.?]*$|what can you do|how do (?:i|you) (?:use|work)"),
    ("i_never_send", r"\b(?:have|did|can|could|will|would|do) you\b.*\b(?:appl(?:y|ied)|sen[dt]|submit(?:ted)?|e-?mail(?:ed)?|contact(?:ed)?)\b|^(?:please )?(?:apply|submit|send) (?:to|for|my|the|this|it)\b"),
    ("draft_document", r"\b(?:write|draft|generate|create|make|prepare|need)\b.*\b(?:cover(?:ing)? letter|cv|resume)\b"),
    ("prepare_interview", r"\b(?:prepare|practi[cs]e|ready|prep|mock|questions?|tips)\b.*\binterview|\binterview\b.*\b(?:prep\w*|practi[cs]e|questions?|tips)\b|prepare me for (?:this|it|the)"),
    ("plan_follow_up", r"\bremind me\b|\b(?:set|create|add|plan|schedule)\b.*\b(?:reminder|follow[\s-]?up)\b"),
    ("follow_ups", r"\bfollow(?:ing|ed)?[\s-]?up|\b(?:overdue|deadlines?|coming up|heard back|no reply|chase)\b"),
    ("update_stage", r"\b(?:mark|move|set|change|update)\b.*\b(?:shortlist\w*|preparing|applied|assessment|interview\w*|offer|reject\w*|withdr\w+|stage|status)\b|^i(?:'ve| have)? (?:just )?(?:applied (?:for|to)|got (?:an? )?(?:offer|interview|reject\w*)|been rejected|was rejected|withdr\w+)"),
    ("outcomes", r"\b(?:outcomes?|results|response rate|interview rate|success rate|statistics|stats|how am i doing|how (?:is|are) (?:my|the) (?:search|applications?) going)\b"),
    ("week_plan", r"\b(?:focus on|priorit\w+|this week|do next|do today|should i do|next steps?)\b|\bwhere (?:do|should|would|can) (?:i|you|we) (?:start|begin)\b"),
    ("search_boards", r"\b(?:search|check|scan|look (?:at|on))\b.*\b(?:job ?boards?|boards|new jobs)\b|\brun (?:a|the|my) search\b"),
    ("missing_skills", r"\b(?:missing|lack\w*|gaps?|learn|improve)\b.*\bskills?\b|\bskills?\b.*\b(?:missing|lack\w*|gaps?|learn|need)\b|what (?:am i|do i) (?:missing|lack\w*)|what should i learn"),
    ("analyse_job", r"\bwhy\b.*\b(?:suitable|good|fit|match|recommend\w*|right)\b|\b(?:suitable|good fit|good match|explain|compare|analy[sz]e|suit me|right for me|should i apply|my chances)\b"),
    ("my_profile", r"\b(?:my profile|about me|know about me|my skills)\b"),
    ("application_history", r"\bmy applications?\b|\bapplications?\b.*\b(?:list|show|all|have i)\b|\b(?:list|show|what|which)\b.*\bapplications?\b|\bhave i applied\b|\b(?:list|show|my|which|any)\b.*\binterviews?\b"),
    ("check_sponsorship", r"\b(?:sponsor\w*|visa)\b"),
    ("search_jobs", r"\b(?:find|show|search|list|look for|any|which|what|get me)\b.*\b(?:jobs?|roles?|positions?|opportunit\w+|vacanc\w+|match\w*)\b|\b(?:strongest|best|top)\b.*\b(?:match\w*|jobs?|opportunit\w+)\b|\b(?:jobs?|roles?)\b.*\b(?:in|near|with|for|that|offer\w*)\b"),
]
# Questions for advice or an explanation. They are answered in words, not with a tool.
OPEN_QUESTION = re.compile(r"^(?:and |so |but )?(?:how (?:should|do|can|would|could|does|much|long)|what(?:'s| is| are| does| do| would)|is my|are my|is it|can you explain|tell me (?:how|about)|explain)\b", re.I)
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}
FIND_WORDS = r"\b(?:jobs|roles|positions|opportunities|vacancies|employers|companies)\b"


def recognise(text: str) -> str:
    """The tool that a request asks for, or an empty string."""
    plain = text.lower().replace("\u2019", "'").strip()
    tool = next((name for name, pattern in RULES if re.search(pattern, plain)), "")
    # "Find jobs that offer sponsorship" is a search. "Does it offer sponsorship?" is about one job.
    if tool in {"check_sponsorship", "analyse_job"} and re.search(FIND_WORDS, plain) and not re.search(r"\b(?:this|that) (?:job|role|one|position)\b", plain):
        return "search_jobs"
    return tool


def find_job(session: Session, conversation: Conversation, text: str) -> tuple:
    """Which job a message is about. Returns (job, candidates), where several candidates mean that it is unclear."""
    plain = text.lower()
    position = re.search(r"\b(first|second|third|fourth|fifth|last)\b(?: one| job| role)?|(?:\bnumber |#)(\d)\b", plain)
    if position and conversation.listed:
        place = int(position[2]) if position[2] else ORDINALS[position[1]]
        if -1 <= place <= len(conversation.listed) and place:
            return session.get(Job, conversation.listed[place - 1 if place > 0 else -1]), []
    words = f" {' '.join(re.findall(r'[a-z0-9]+', plain))} "
    named = {company for company in session.scalars(select(Job.company).where(Job.company.is_not(None), Job.status != "filtered").distinct())
             if len(tidy(company)) > 2 and f" {tidy(company)} " in words}
    if named:
        jobs = session.scalars(select(Job).where(Job.company.in_(named), Job.status != "filtered").order_by(Job.updated_at.desc())).all()

        def fit(job: Job) -> tuple:
            title = [word for word in re.findall(r"[a-z0-9]+", job.title.lower()) if len(word) > 2]
            return sum(f" {word} " in words for word in title) / (len(title) or 1), job.status in STAGES
        ranked = sorted(jobs, key=fit, reverse=True)
        if len(ranked) == 1 or fit(ranked[0]) > fit(ranked[1]):
            return ranked[0], []
        if conversation.focus_uid not in {job.uid for job in ranked}:
            return None, ranked[:6]
    return (session.get(Job, conversation.focus_uid) if conversation.focus_uid else None), []


def read_search(text: str, session: Session) -> tuple:
    """Turn a sentence into filters. Returns (filters, what was understood, in words)."""
    plain, found, words = f" {text.lower()} ", Filters(), []

    def take(pattern: str) -> re.Match | None:
        nonlocal plain
        match = re.search(pattern, plain)
        if match:
            plain = plain.replace(match[0], " ", 1)
        return match

    if take(r"\b(?:explicitly )?(?:offer\w*|provid\w*|with|have|has|that sponsor|who sponsor)?\s*(?:visa )?sponsor\w*(?: visas?)?\b"):
        found.sponsorship = "offers"
        words.append("sponsorship offered in the advert")
    if match := take(r"(?:over|above|at least|more than|from|paying|minimum(?: of)?)\s*£?\s?(\d{2,3})(?:,000|k|000)\b|£\s?(\d{2,3})(?:,000|k)"):
        found.salary_min = int(match[1] or match[2]) * 1000
        words.append(f"£{found.salary_min:,} or more")
    if match := take(r"\b(?:from |in |posted )*(?:the )?(?:last|past|this) (?:(\d+) )?(day|week|month)s?\b|\btoday\b"):
        found.days = int(match[1] or 1) * {"day": 1, "week": 7, "month": 30}[match[2]] if match[2] else 1
        words.append(f"posted in the last {found.days} {'day' if found.days == 1 else 'days'}")
    levels = {"graduate": r"\bgrad(?:uate)?s?\b", "junior": r"\bjuniors?\b", "entry": r"\bentry[\s-]level\b", "internship": r"\bintern(?:ship)?s?\b"}
    if wanted := [name for name, pattern in levels.items() if take(pattern)]:
        found.level = ",".join(wanted)
        words.append(f"{' or '.join(wanted)} level")
    for name, pattern in (("remote", r"\bremote\b"), ("hybrid", r"\bhybrid\b"), ("onsite", r"\bon-?site\b|\bin (?:the )?office\b")):
        if take(pattern):
            found.work_mode = name
            words.append(name)
    if match := re.search(r"\b(?:in|near|around) ((?:[a-z]+ ){1,3}?)(?=that\b|with\b|which\b|for\b|and\b|paying\b|offer\w*|[?.!,]|$|\s*$)", re.sub(r"\s+", " ", re.sub(r"([?.!,])", r" \1", plain))):
        place = match[1].strip()
        if canonical(place) not in PATTERNS and place not in {"it", "tech", "software", "my area", "the uk", "uk"}:
            found.location = place.title()
            plain = plain.replace(f" {place}", " ", 1)
            words.append(f"in {found.location}")
    if named := sorted(skills_in(plain) | {canonical(word) for word in re.findall(r"[a-z0-9+#.]+", plain) if canonical(word) in PATTERNS and len(word) > 2}):
        found.skill = named[0]  # one skill is enough to narrow a list, and more would often leave nothing
        words.append(f"naming {named[0]}")
        plain = re.sub(re.escape(named[0].lower()), " ", plain)
    role = [re.sub(r"(?:ing|s)$", "", word) for word in re.findall(r"\b(?:software|hardware|systems?|data|web|backend|frontend|full|stack|mobile|embedded|network|security|cloud|devops|test|support|it"
                                                                     r"|engineer(?:ing|s)?|developers?|analysts?|scientists?|technicians?|consultants?|administrators?|researchers?|silicon|machine|learning)\b", plain)]
    if role:
        found.title = " ".join(dict.fromkeys(role))
        words.append(f"\"{found.title}\" in the title")
    return found, words


def read_day(text: str) -> date | None:
    """'tomorrow', 'in 3 days', 'next Friday' or '14 January'."""
    plain, today = text.lower(), date.today()
    if "tomorrow" in plain:
        return today + timedelta(days=1)
    if match := re.search(r"\bin (?:(\d+)|a|one|two|three) (day|week)s?\b", plain):
        number = int(match[1]) if match[1] else {"two": 2, "three": 3}.get(match[0].split()[1], 1)
        return today + timedelta(days=min(number, 365) * (7 if match[2] == "week" else 1))
    for place, name in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]):
        if name in plain:
            return today + timedelta(days=(place - today.weekday() - 1) % 7 + 1)
    if "next week" in plain:
        return today + timedelta(days=7)
    from .mail import _when
    found = _when([text], today)
    return date.fromisoformat(found[:10]) if found else None


def _stage(text: str) -> str:
    plain = text.lower()
    target = re.search(r"\b(?:to|as)\b(.*)$", plain)
    for part in ([target[1]] if target else []) + [plain]:
        if stage := next((name for name, pattern in STAGE_WORDS.items() if re.search(rf"\b(?:{pattern})\b", part)), ""):
            return stage
    return ""


def answer(turn: Turn, tool: str, candidates: list) -> Reply:
    """Use one tool. If it needs a job and it is unclear which, ask."""
    about_this = turn.job and (tool in ABOUT_ONE_JOB or re.search(r"\b(?:this|that|it|the)\b(?! week)", turn.text.lower()) is not None)
    if tool in ABOUT_ONE_JOB and not turn.job:
        options = candidates or turn.session.scalars(select(Job).where(Job.status.in_(STAGES)).order_by(Job.updated_at.desc()).limit(6)).all()
        if not options:
            return Reply("Which job do you mean? Ask me to find some jobs first, or open one and press Ask about this job.", tool)
        _remember(turn.conversation, [{"uid": job.uid} for job in options])
        return Reply("Which job do you mean? You can say \"the first one\", or name the employer.", tool, [{"type": "jobs", "jobs": [_short(job, turn.matcher) for job in options]}])
    if tool not in ABOUT_ONE_JOB and not about_this:
        turn.job = None
    return TOOLS[tool](turn)


# --- small helpers

def _lacking(item: dict) -> str:
    how = {"required": "asked for", "optional": "nice to have", "mentioned": "only mentioned"}[item["level"]]
    return f"{' or '.join(item['skills'])} ({how})" + (f". {item['evidence'][0]}" if item["evidence"] else "")


def _name(job: Job) -> str:
    return f"{job.title}{_at(job.company)}"


def _at(company: str | None) -> str:
    return f" at {company}" if company else ""


def _remember(conversation: Conversation, items: list) -> None:
    conversation.listed = list(dict.fromkeys(item["uid"] for item in items))[:10]
    if len(conversation.listed) == 1:
        conversation.focus_uid = conversation.listed[0]


def _short(job: Job, matcher: Matcher) -> dict:
    match = matcher.match(job)
    return {"uid": job.uid, "title": job.title, "company": job.company or "", "location": job.location or "", "score": match and match["score"], "why": match["why"] if match else "", "status": job.status,
            "sponsorship": job.sponsorship or "", "licence": job.licence or ""}


def _jobs(items: list) -> dict:
    return {"type": "jobs", "jobs": [{**{name: item[name] for name in ("uid", "title", "company", "location", "status", "sponsorship", "licence")},
                                      "score": item["match"] and item["match"]["score"], "why": item["match"]["why"] if item["match"] else ""} for item in items]}


def _items(title: str, lines: list) -> dict:
    return {"type": "list", "title": title, "items": [{"text": line} for line in lines if line]}


def _open(job: Job) -> dict:
    return {"type": "link", "label": "Open the job", "to": f"/jobs/{quote(job.uid, safe='')}"}


def _action(kind: str, label: str, **details) -> dict:
    return {"kind": kind, "label": label, "details": details, "status": "offered", "result": "", "to": ""}


def _board_search(session: Session) -> dict | None:
    from .discovery import usable_sources
    search = next((item for item in session.scalars(select(JobSearch).order_by(JobSearch.id)) if usable_sources(item)), None)
    return _action("search", f"Search with \"{search.name}\"", search_id=search.id) if search else None


def _needs_profile(tool: str) -> Reply:
    return Reply("I need your profile for that. Add your skills or upload your CV first.", tool, [{"type": "link", "label": "Open my profile", "to": "/profile"}])
