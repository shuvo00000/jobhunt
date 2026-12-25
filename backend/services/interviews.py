"""Preparing for an interview: questions for one job, and feedback on answers.

The feedback comes from rules that can be explained: which points were mentioned,
whether a story has all its parts, how long it is. A model may add comments, but
never the score.
"""

from __future__ import annotations

import re

from ..models import Job
from .matching import Matcher
from .question_bank import ALWAYS, ASK_THEM, BEHAVIOURAL, PRACTICE, SAME_AS, TECHNICAL
from .requirements import MENTIONED
from .writing import points as split_points

STAR = [  # a good story has all four
    ("Situation", "Say where and when it happened", r"\b(?:when|while|during|last|in (?:my|20\d\d|the)|at (?:my|the|[A-Z])|as (?:a|an|part)|there was|project)\b"),
    ("Task", "Say what was needed, or what the problem was", r"\b(?:need\w*|had to|goal|aim|problem|issue|task|responsib\w+|asked|deadline|wanted|requir\w+|because|failing|broken|slow)\b"),
    ("Action", "Say what you did yourself, starting sentences with \"I\"", r"\bI(?:'d| then| also| first)? (?!was\b|am\b|had\b|think\b|feel\b|like\b|would\b)\w+"),
    ("Result", "Say how it ended, with a number if you have one", r"\b(?:result\w*|so that|in the end|finally|reduc\w+|increas\w+|sav\w+|improv\w+|faster|finished|delivered|shipped|worked|learn\w*|now|afterwards|led to|\d+ ?%)\b"),
]


def topics(job: Job, matcher: Matcher) -> list:
    """The skills this job is likely to ask about, the most important first."""
    asked = [matcher.judge(item) for item in matcher.requirements(job).skills]
    named = [item for item in asked if item["level"] != MENTIONED] or asked
    found = []
    for item in named:
        # For "Java, Python or similar", an interviewer will ask about the one you know.
        for name in item["matched"][:2] or item["skills"][:1]:
            found.append({"skill": name, "status": item["status"], "sentence": item["sentence"], "practice": PRACTICE.get(name) or PRACTICE.get(SAME_AS.get(name, ""), [])})
    return list({item["skill"]: item for item in found}.values())[:10]


def overview(job: Job, matcher: Matcher) -> dict:
    """What to look at before the interview."""
    listed = topics(job, matcher)
    wanted = {item["skill"] for item in listed}
    stories = sorted(((label, sorted(names & wanted)) for label, names in matcher.experiences), key=lambda item: -len(item[1]))
    return {"topics": listed, "projects": [{"name": label, "skills": names} for label, names in stories if names][:3], "ask_them": ASK_THEM}


def questions(job: Job | None, matcher: Matcher, kinds: list, count: int) -> list:
    """Questions for one session, mixed from what the job asks for and what is in the profile."""
    pools = {"technical": _technical(job, matcher), "behavioural": _behavioural(job, matcher), "project": _projects(job, matcher)}
    chosen, place = [], 0
    while len(chosen) < count and any(pools[kind][place:] for kind in kinds):
        chosen += [pools[kind][place] for kind in kinds if place < len(pools[kind])]
        place += 1
    return [{**question, "id": number, "answer": "", "feedback": None} for number, question in enumerate(chosen[:count], 1)]


def _question(kind: str, skill: str, text: str, points: list, outline: list | None = None) -> dict:
    return {"kind": kind, "skill": skill, "text": text, "points": [{"label": label, "pattern": pattern} for label, pattern in points], "outline": outline or []}


def _technical(job: Job | None, matcher: Matcher) -> list:
    names = [item["skill"] for item in topics(job, matcher)] if job else sorted(matcher.known)
    found, seen = [], set()
    for turn in range(2):  # one question for each skill before a second one for any
        for name in names:
            bank = TECHNICAL.get(name) or TECHNICAL.get(SAME_AS.get(name, "")) or [_general(name, name in matcher.known)]
            if turn < len(bank) and bank[turn][0] not in seen:
                seen.add(bank[turn][0])
                found.append(_question("technical", name, *bank[turn]))
    return found


def _general(name: str, known: bool) -> tuple:
    """For a skill that the bank has no question about."""
    if known:
        return (f"What have you used {name} for, and what did you find difficult about it?",
                [("what you made or did with it", r"built|made|used|wrote|project|for\b"), ("something specific about how it works", r"because|by\b|using|when|which"),
                 ("a difficulty, and how you got past it", r"difficult|hard|problem|issue|learn|solv|fix")])
    return (f"This job asks for {name}. How would you go about learning it?",
            [("being honest about where you are now", r"not (?:yet|used)|haven't|have not|new to|only|little"), ("something close that you know already", r"similar|already|know|used|like"),
             ("a concrete plan, such as something small to build", r"build|project|tutorial|documentation|practi[cs]e|course|read")])


def _behavioural(job: Job | None, matcher: Matcher) -> list:
    themes = list(matcher.requirements(job).soft_skills) if job else []
    return [_question("behavioural", name, BEHAVIOURAL[name][0], [], outline(matcher)) for name in dict.fromkeys([*themes, *ALWAYS])]


def _projects(job: Job | None, matcher: Matcher) -> list:
    found = []
    for item in overview(job, matcher)["projects"] if job else [{"name": label, "skills": sorted(names)} for label, names in matcher.experiences[:3]]:
        used = f" You used {item['skills'][0]} there. Why was it the right choice?" if item["skills"] else ""
        found.append(_question("project", item["name"], f"Tell me about {item['name']}. What was the hardest part, and what would you do differently?{used}",
                               [("what it does and who it is for", r"\b(?:for|users?|people|lets|allows|helps|used by|it (?:is|was))\b"), ("the hardest part", r"hard|difficult|challeng|problem|tricky|struggl"),
                                ("what you decided, and why", r"because|chose|decided|instead|reason|so that|trade"), ("what you would change", r"would|next time|differently|improve|better|again")],
                               outline(matcher, item["name"])))
    if job:
        found.append(_question("project", "Motivation", f"Why do you want to work as {job.title}{f' at {job.company}' if job.company else ''}?",
                               [("something specific about the work or the company", r"product|team|build|customer|work on|technolog|problem|mission"), ("how it fits what you have done", r"\bmy\b|I(?:'ve| have| built| worked| enjoy)"),
                                ("what you want to learn or do next", r"learn|grow|next|want|become")]))
    return found


def outline(matcher: Matcher, about: str = "") -> list:
    """The start of a story, using only what the profile says. What it does not say is left for you."""
    profile = matcher.profile
    items = [(item.name, item.description) for item in profile.projects] + [(f"{item.title} at {item.employer}", item.description) for item in profile.employment]
    items = [item for item in items if item[1]]
    if not items:
        return ["Your profile has no project or job with a description yet. Add one, and it will be used here."]
    name, text = next((item for item in items if item[0] == about), items[0])
    lines = split_points(text)
    result = next((line for line in lines if re.search(r"\d", line)), "")
    return [f"Situation: {name}.", "Task: your profile does not say why this was needed. Add it in one sentence.", f"Action: {lines[0]}",
            f"Result: {result}" if result else "Result: your profile gives no result. Think of a number, or of what someone could do afterwards."]


def feedback(question: dict, answer: str) -> dict:
    """Score an answer from 1 to 5, and say exactly why."""
    count = len(re.findall(r"\w+", answer))
    story = question["kind"] == "behavioural"
    if story:
        parts = [(name, hint, bool(re.search(pattern, answer, re.I if name != "Action" else 0))) for name, hint, pattern in STAR]
        good, missing = [name for name, _, found in parts if found], [f"{name}: {hint.lower()}" for name, hint, found in parts if not found]
        share = len(good) / len(parts)
    else:
        found = [(point["label"], bool(re.search(point["pattern"], answer, re.I))) for point in question["points"]]
        good, missing = [label for label, hit in found if hit], [label for label, hit in found if not hit]
        share = len(good) / len(found) if found else None
    tips = []
    if count < 40:
        tips.append(f"This is short ({count} words). Aim for about a minute of speaking, which is 100 to 150 words.")
    elif count > 300:
        tips.append(f"This is long ({count} words). Try to say it in under two minutes, which is about 250 words.")
    if story:
        if not re.search(r"\d", answer):
            tips.append("There is no number in it. One real number makes a story easier to believe.")
        if len(re.findall(r"\bwe\b", answer, re.I)) > len(re.findall(r"\bI\b", answer)):
            tips.append("You say \"we\" more than \"I\". Make clear which part was yours.")
        if not re.search(BEHAVIOURAL[question["skill"]][1], answer, re.I):
            tips.append("Check that it answers the question that was asked.")
    score = None
    if share is not None:
        score = 1 + round(4 * share)
        if count < 15:
            score = 1
        elif count < 40:
            score = min(score, 3)
    return {"score": score, "good": good, "missing": missing, "tips": tips, "comment": "", "comment_by": ""}


def summarise(session_questions: list) -> dict:
    """How the whole session went, by kind of question."""
    answered = [item for item in session_questions if item["feedback"]]
    scores: dict = {}
    for item in answered:
        if item["feedback"]["score"]:
            scores.setdefault(item["kind"], []).append(item["feedback"]["score"])
    everything = [score for values in scores.values() for score in values]
    weakest = sorted((item for item in answered if (item["feedback"]["score"] or 5) <= 2), key=lambda item: item["feedback"]["score"])
    return {"answered": len(answered), "total": len(session_questions), "average": round(sum(everything) / len(everything), 1) if everything else None,
            "by_kind": {kind: round(sum(values) / len(values), 1) for kind, values in scores.items()}, "counts": {kind: len(values) for kind, values in scores.items()}, "practise": list(dict.fromkeys(item["skill"] for item in weakest))[:5]}
