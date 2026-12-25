"""What the assistant asks a model for, when its rules do not recognise a request.

First the model picks one tool from the list, or none. Only if none fits does it
answer in its own words. Those words are checked: a sentence about you may not name
a skill or number that is not in your data, and none may claim to have done something.
"""

from __future__ import annotations

import re

from ..services.assistant import OPEN_QUESTION, TOOLS, Turn
from ..services.grounding import split_sentences, unsupported
from ..services.writing import evidence
from .job_review import find_points, profile_facts
from .providers import Provider, one_at_a_time

PICK_SYSTEM = """You choose which tool of a job search application fits a request. Answer with the name of one tool.
Choose none if the request is a general question, small talk, or not about the person's own job search."""

ANSWER_SYSTEM = """You are the assistant in a job search application. Answer in plain UK English, in at most 120 words, and say "you".
The facts are all you know about this person and this job. Do not add facts about them. If the answer is not in the facts, say what is missing.
You cannot do anything in the application, so never say that you did or will do something. General career questions may be answered from general knowledge."""

CLAIMS_ACTION = re.compile(r"\bI(?:'ve| have|'ll| will| am|'m)?\s+(?:just |now |already |also )?(?:sent|send|updat\w+|appl(?:ied|y|ying)|submit\w*|schedul\w+|sav(?:ed|e|ing)|creat\w+|add(?:ed|ing)?|mov(?:ed|e|ing)|delet\w+|contact\w*|book\w*|set (?:up|a))\b", re.I)


def pick_tool(text: str, model: Provider) -> str:
    """The name of a tool, or an empty string."""
    if OPEN_QUESTION.search(text.strip()):
        return ""  # models reached for a tool here, although an answer was wanted
    offered = {name: tool for name, tool in TOOLS.items() if name not in ("what_i_can_do", "i_never_send")}
    listed = "\n".join(f"- {name}: {tool.__doc__}" for name, tool in offered.items())
    schema = {"type": "object", "properties": {"tool": {"type": "string", "enum": [*offered, "none"]}}, "required": ["tool"], "additionalProperties": False}
    with one_at_a_time:
        chosen = model.ask_json(PICK_SYSTEM, f"Tools:\n{listed}\n\nRequest: {text[:500]}", schema).get("tool")
    return chosen if chosen in TOOLS else ""


def talk(turn: Turn, model: Provider) -> str:
    """An answer in the model's words, without the sentences that cannot be right. It can be empty."""
    facts = profile_facts(turn.matcher.profile) if turn.matcher.profile else []
    source = evidence(turn.matcher.profile) if turn.matcher.profile else ""
    if turn.job:
        matches, gaps = find_points(turn.job, turn.matcher) if turn.matcher.ready else ([], [])
        facts += [f"The job: {turn.job.title} at {turn.job.company or 'an unnamed employer'}, {turn.job.location or ''}"]
        facts += [f"The job wants: {point.need} ({point.plain})" for point in (*matches, *gaps)]
        source += f"\n{turn.job.title}\n{turn.job.company}\n{turn.job.description}"
    earlier = [f"{'Person' if message.role == 'you' else 'You'}: {message.text[:200]}" for message in turn.conversation.messages[-5:-1]]
    prompt = "Facts:\n" + "\n".join(f"- {fact}" for fact in facts or ["(none yet)"]) + ("\n\nEarlier:\n" + "\n".join(earlier) if earlier else "") + f"\n\nQuestion: {turn.text[:1000]}"
    schema = {"type": "object", "properties": {"answer": {"type": "string", "maxLength": 900}}, "required": ["answer"], "additionalProperties": False}
    with one_at_a_time:
        text = str(model.ask_json(ANSWER_SYSTEM, prompt, schema).get("answer") or "")
    kept = []
    for sentence in split_sentences(re.sub(r"[ \t]+", " ", text).strip(" {}")):
        # Advice such as "you could learn Rust" is fine. "You have used Rust" is not, unless the profile says so.
        about_you = re.search(r"\b(?:you(?:'ve| have| are|'re| know| used| built| worked)|your)\b", sentence, re.I) and not re.search(r"\b(?:could|should|might|would|can|if|try|consider|ask)\b", sentence, re.I)
        if CLAIMS_ACTION.search(sentence) or (about_you and unsupported(sentence, f"{source}\n{turn.text}", turn.matcher.known)):
            continue
        kept.append(sentence)
    if kept and not re.search(r"[.!?]$", kept[-1]):
        kept.pop()
    return " ".join(kept)
