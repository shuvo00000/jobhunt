"""Checking that written text claims nothing the profile does not support.

This cannot prove that a sentence is true. It finds what models were seen to invent
when tried on real adverts: skills, numbers, names, big claims about experience, and
above all the advert's own wording handed back as if it described the candidate.
"""

from __future__ import annotations

import re

from .skills import skills_in

BIG_CLAIMS = re.compile(r"\b(?:expert\w*|extensive\w*|proven track record|seasoned|mastery|world[\s-]class|years of (?:\w+ )?experience|led a team|award[\s-]winning"
                        r"|highly experienced|deep expertise|commercial experience|industry experience|senior|(?:solid|strong|deep|thorough) (?:understanding|foundation|grasp|knowledge)"
                        r"|(?:final|first|second|third)[\s-]year|during my (?:degree|studies|internship|placement|time)|in a team|team of)\b", re.I)
# Words that only join or phrase things. Anything else in a reworded CV line must come from the original line.
NEUTRAL = """about above across after also and are based been before both built building created creating designed designing developed developing each enabling
    for from has have helped implemented implementing including into its like made maintained more new not over produced providing several set some such
    that the their them then these this through together under used uses using via was were when where which while who whose will with within wrote written
    allowing between data-driven delivering supporting supports handled handling resolved ran running""".split()
WISH = re.compile(r"\b(?:look forward|would (?:like|love|welcome)|excited|keen|eager|interested|hope|happy to|thank|applying|apply for|want to|enjoy talking)\b", re.I)
NAME = re.compile(r"(?<![.!?:]\s)(?<!^)(?<![\u2022\"(])\b([A-Z][A-Za-z0-9&+#.-]*[A-Za-z0-9+#])", re.M)
ALLOWED = {"i'm", "i've", "i'd", "i'll", "dear", "yours", "hiring", "manager", "uk", "cv", "english", "british"}


def unsupported(text: str, source: str, known: set | frozenset = frozenset()) -> list:
    """What this text mentions that the source does not, in words a person can act on."""
    problems = [f"the skill {name}" for name in sorted(skills_in(text) - skills_in(source) - set(known))]
    have = source.lower().replace(",", "")
    problems += [f"the number {number}" for number in dict.fromkeys(re.findall(r"\d+(?:\.\d+)?%?", text.replace(",", ""))) if not re.search(rf"(?<!\d){re.escape(number)}(?!\d)", have)]
    problems += [f"the claim \"{match[0]}\"" for match in BIG_CLAIMS.finditer(text) if match[0].lower() not in have]
    in_source = set(re.findall(r"[a-z0-9+#&]+", source.lower()))
    for name in dict.fromkeys(NAME.findall(text)):
        parts = re.findall(r"[a-z0-9+#&]+", name.lower())
        if name.lower() not in ALLOWED and not skills_in(name) and any(part not in in_source and part.rstrip("s") not in in_source for part in parts):
            problems.append(f"the name {name}")
    return problems


def _stems(text: str) -> dict:
    return {re.sub(r"(?:ing|ed|ions?|ments?|es|s|e)$", "", word)[:7]: word for word in re.findall(r"[a-z][a-z+#]{2,}", text.lower())}


def new_words(text: str, source: str) -> list:
    """Words with a meaning of their own that the source does not contain."""
    have, neutral = _stems(source), _stems(" ".join(NEUTRAL))
    return [word for stem, word in _stems(text).items() if stem not in have and stem not in neutral]


def borrowed(sentence: str, source: str, advert: str) -> list:
    """Words from the advert that the profile never uses. Harmless about the job, false about the person."""
    if WISH.search(sentence):
        return []
    wanted = _stems(advert)
    return [word for word in new_words(sentence, source) if len(word) > 4 and next(iter(_stems(word))) in wanted]


def copied(sentence: str, advert: str, run: int = 8) -> bool:
    """Whether a sentence repeats a stretch of the advert word for word."""
    said, wanted = re.findall(r"\w+", sentence.lower()), " ".join(re.findall(r"\w+", advert.lower()))
    return any(f" {' '.join(said[place:place + run])} " in f" {wanted} " for place in range(len(said) - run + 1))


def split_sentences(text: str) -> list:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z\"])", text) if part.strip()]
