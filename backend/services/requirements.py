"""Reading what an advert asks for: skills, education, duties and soft skills.

Adverts rarely give a plain list. They say "one or more of Java, Python or C++",
put extras under "Desirable", and name their own tools in a paragraph about the
company. Treating all of those as requirements would mark everybody down, so
each skill gets a level, and alternatives are kept together as one requirement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from jobhunt_core.text import sentences

from .skills import find_skills, patterns_for

REQUIRED, OPTIONAL, MENTIONED = "required", "optional", "mentioned"
RANK = {REQUIRED: 3, OPTIONAL: 2, MENTIONED: 1}
DUTIES, OTHER, COMPANY = "duties", "other", "company"

# Checked in this order against short lines. What follows a heading belongs to it.
HEADINGS = [(section, re.compile(rf"^(?:{pattern})", re.I)) for section, pattern in (
    (OPTIONAL, r"desirable|nice[\s-]to[\s-]ha\w+|bonus|preferred|good to have|advantageous|what we value|(?:it )?would be (?:a )?(?:bonus|great|nice)|extra credit"),
    (REQUIRED, r"(?:key |minimum |basic |essential |role |job )?(?:requirements?|qualifications?)\b|essential|must[\s-]haves?|what we require"
               r"|what we(?:'re| are) looking for|what you(?:'ll| will)? (?:need|bring|have)|you should apply if|we'd love to hear from you"
               r"|about you|who you are|you(?:'ll| will)? (?:have|need|bring)|your (?:skills|experience|profile|background)|the ideal candidate"
               r"|person specification|(?:technical |key )?skills(?: (?:and|&) \w+)?\W*$|(?:skills|experience)\W*$"),
    (DUTIES, r"(?:core |key |main )?responsib\w*|(?:key )?duties|what you(?:'ll| will) (?:do|be)|what you(?:'ll| will) work on|your (?:day|role|responsib)"
             r"|a typical day|day[\s-]to[\s-]day|in this role"),
    (OTHER, r"the role|about the (?:job|role|position)|job (?:summary|description)|role overview|overview"),
    (COMPANY, r"(?:our )?benefits|perks|what's in it|what we offer|why (?:join|work)|about (?:us|our|the (?:team|company))|the team|join|life at|how we"
              r"|equal|diversity|sponsorship|locations?|to apply|how to apply|(?:the |our )?(?:interview|application|hiring)|technologies we use|our (?:tech|stack|team|values)"
              r"|access to controlled|(?:a|an) \w+(?:-\w+)? company|we rely heavily|salary|compensation|about \w+\W*$"),
)]
ASKS = re.compile(
    r"\b(?:experience|experienced|proficien\w+|familiar\w*|knowledge|understanding|must|you(?:'ll)? have|strong|skilled|skills? in|competen\w+"
    r"|confident|fluen\w+|background in|coding in|ability to)\b", re.I)
EXTRA = re.compile(
    r"\b(?:nice to have|bonus|desirable|advantageous|beneficial|ideally|preferred|not (?:essential|required)|further value"
    r"|(?:is|are|be|also) (?:an? )?(?:big |real |strong |huge |definite )?(?:plus|advantage|useful|welcome|helpful)|other useful)\b", re.I)
CHOICE_BEFORE = re.compile(r"\b(?:such as|one or more|one of|at least one|any of|e\.?g\.?|for example|like)\b[^.;]{0,60}$", re.I)
CHOICE_AFTER = re.compile(r"^[\s,)]*(?:(?:or|and/or)\s+(?:(?:a|an|any)\s+)?(?:similar|other|another|equivalent|comparable|related|(?-i:[A-Z]))|etc\b)", re.I)
# Up to two names that are not known skills may sit in the middle: "Python, TCL, Perl or Shell".
JOINER = re.compile(r"^[\s,/()]*(?:[A-Za-z][\w+#.-]*\s*,\s*){0,2}(?:(?:and|or|and/or)[\s/(]*)?$", re.I)

SOFT_SKILLS = {
    "Communication": r"communicat\w+", "Teamwork": r"team[\s-]?work\w*|collaborat\w+|team player", "Problem solving": r"problem[\s-]solv\w+|solve \w+ problems",
    "Ownership": r"ownership|self[\s-](?:starter|motivated|directed)|initiative|proactive\w*|autonom\w+", "Adaptability": r"adaptab\w+|fast[\s-]paced|ambigu\w+",
    "Attention to detail": r"attention to detail|detail[\s-]oriented", "Willingness to learn": r"eager\w* to learn|willing\w* to learn|desire to learn|learn quickly|curio\w+",
    "Leadership": r"leadership|mentor\w*", "Organisation": r"time management|organisational skills|prioriti[sz]\w+",
}

LEVELS = ["school", "foundation", "bachelor", "master", "doctorate"]
DEGREES = [
    ("foundation", r"\b(?:hnc|hnd|foundation degree)\b"),
    ("bachelor", r"\b(?:bachelor\w*|b\.?sc|b\.?eng|b\.s|undergraduate degree|honours degree)\b"),
    ("master", r"\b(?:master'?s|m\.?sc|m\.?eng)\b"), ("doctorate", r"\b(?:ph\.?d|doctorate)\b"),
]
# A degree with no level named means a bachelor's.
ANY_DEGREE = re.compile(r"\b(?:engineering|relevant|university|technical|stem|numerate) degree\b|\bdegree\s+(?:in|or|level|from|qualified)\b|\bdegree-level\b|\ba degree\b", re.I)
NOT_A_DEGREE = re.compile(r"\b(?:high|large|great|certain|some) degree\b|\bdegree of\b|\bnot\b[^.;]{0,40}\b(?:degree|qualifications?)\b", re.I)
FIELDS = {
    "computing": r"comput\w+|software|informatics|information (?:technology|systems)|cyber\w*|data science|machine learning|artificial intelligence|\bML\b|\bAI\b|\bIT\b",
    "engineering": r"engineering", "mathematics": r"math\w*|statistics", "science": r"physics|chemistry|science\b(?<!computer science)(?<!data science)",
    "business": r"business|economics|finance|accounting|management",
}
ANY_FIELD = re.compile(r"\b(?:any (?:subject|discipline|field)|related|relevant|similar|numerate|stem|technical (?:field|discipline|degree|subject))\b", re.I)


@dataclass(frozen=True)
class Requirement:
    skills: tuple  # more than one means that any of them will do
    level: str
    sentence: str


@dataclass(frozen=True)
class Degree:
    level: str
    fields: tuple
    open_field: bool
    or_experience: bool
    needs_2_1: bool
    sentence: str


@dataclass(frozen=True)
class Requirements:
    skills: tuple = ()
    separated: bool = False  # whether the advert itself says which skills matter most
    degree: Degree | None = None
    graduation: str = ""
    duties: tuple = ()
    soft_skills: tuple = field(default_factory=tuple)


@lru_cache(maxsize=8192)
def read_requirements(title: str, description: str, extra_skills: tuple = ()) -> Requirements:
    patterns = patterns_for(f"{title}\n{description}", extra_skills)
    parts = _sections(description, patterns)
    skills, separated = _skills(title, parts, patterns)
    return Requirements(
        skills=skills, separated=separated, degree=_degree(parts),
        graduation=next((sentence for section, sentence in parts if section != COMPANY
                         and re.search(r"\bgraduat(?:e|ing)\s+(?:in|by|before|between)\b[^.]{0,25}\b20\d\d\b", sentence, re.I)), ""),
        duties=tuple(sentence for section, sentence in parts if section == DUTIES and len(sentence) > 25)[:8],
        soft_skills=tuple(name for name, pattern in SOFT_SKILLS.items()
                          if any(section != COMPANY and re.search(rf"\b(?:{pattern})\b", sentence, re.I) for section, sentence in parts)),
    )


def asked_lines(description: str, limit: int = 24) -> list:
    """The sentences that say what the employer wants, in the order of the advert."""
    parts = [(section, sentence) for section, sentence in _sections(description, patterns_for(description)) if len(sentence) > 15]
    asked = [sentence for section, sentence in parts if _level(section, sentence) != MENTIONED and section != DUTIES]
    if len(asked) < 3:  # an advert with no clear requirements, so offer everything that is not about the company
        asked = [sentence for section, sentence in parts if section != COMPANY]
    return list(dict.fromkeys(asked))[:limit]


def _sections(description: str, patterns: dict) -> list:
    """Label every sentence with the section it is in. Headings themselves are left out."""
    parts, section = [], OTHER
    for line in description.replace("\u2019", "'").split("\n"):
        heading = re.sub(r"^[^A-Za-z]+", "", line).strip()
        if len(heading) <= 60 and not heading.endswith("."):
            found = next((name for name, pattern in HEADINGS if pattern.search(heading)), None)
            # "Skills: Python, SQL" on one line is a heading and its content together.
            if found and (":" not in heading.rstrip(": ") or not find_skills(heading, patterns)):
                section = found
                continue
        parts += [(section, sentence) for sentence in sentences(line)]
    return parts


def _level(section: str, sentence: str) -> str:
    if section == COMPANY:
        return MENTIONED
    if section == OPTIONAL or EXTRA.search(sentence):
        return OPTIONAL
    return REQUIRED if section == REQUIRED or ASKS.search(sentence) else MENTIONED


def _skills(title: str, parts: list, patterns: dict) -> tuple:
    single, groups = {}, {}

    def note(table: dict, key, level: str, sentence: str) -> None:
        if key not in table or RANK[level] > RANK[table[key][0]]:
            table[key] = (level, sentence)

    for _, _, name in find_skills(title, patterns):
        note(single, name, REQUIRED, title)
    for section, sentence in parts:
        level = _level(section, sentence)
        for run, is_choice in _runs(sentence, patterns):
            if is_choice and len(set(run)) > 1:
                note(groups, frozenset(run), level, sentence)
            else:
                for name in run:
                    note(single, name, level, sentence)

    kept = []
    for names, (level, sentence) in sorted(groups.items(), key=lambda item: (-RANK[item[1][0]], len(item[0]), sorted(item[0]))):
        demanded = any(name in single and RANK[single[name][0]] >= RANK[level] for name in names)
        if not demanded and not any(names & set(other.skills) for other in kept):
            kept.append(Requirement(tuple(sorted(names)), level, sentence))
    in_groups = {name for group in kept for name in group.skills}
    kept += [Requirement((name,), level, sentence) for name, (level, sentence) in single.items() if name not in in_groups]
    separated = any(item.level == REQUIRED for item in kept)
    if not separated:  # nothing says what matters, so what is named is the best evidence there is
        kept = [Requirement(item.skills, REQUIRED if item.level == MENTIONED else item.level, item.sentence) for item in kept]
    return tuple(sorted(kept, key=lambda item: (-RANK[item.level], item.skills))), separated


def _runs(sentence: str, patterns: dict) -> list:
    """Group skills that sit together in a list, and say whether the list is a choice."""
    runs: list = []
    for start, end, name in find_skills(sentence, patterns):
        if runs and start < runs[-1]["end"]:
            continue  # "C" inside "C++", or two names for the same words
        if runs and JOINER.match(sentence[runs[-1]["end"]:start]):
            runs[-1]["between"] += sentence[runs[-1]["end"]:start]
            runs[-1]["names"].append(name)
            runs[-1]["end"] = end
        else:
            runs.append({"start": start, "end": end, "names": [name], "between": ""})
    return [(run["names"], bool(re.search(r"\bor\b|/", run["between"], re.I) or CHOICE_AFTER.search(sentence[run["end"]:])
                                or CHOICE_BEFORE.search(sentence[:run["start"]]))) for run in runs]


def _degree(parts: list) -> Degree | None:
    for section, sentence in parts:
        if section in {COMPANY, OPTIONAL} or NOT_A_DEGREE.search(sentence):
            continue
        levels = [name for name, pattern in DEGREES if re.search(pattern, sentence, re.I)]
        if not levels:
            if not ANY_DEGREE.search(sentence):
                continue
            levels = ["bachelor"]
        only_extra = re.search(r"\b(?:is|are|would be|be) (?:an? )?(?:plus|bonus|desirable|preferred|advantage\w*)", sentence, re.I)
        if only_extra:
            continue
        fields = tuple(name for name, pattern in FIELDS.items() if re.search(pattern, _after_degree(sentence), re.I))
        return Degree(min(levels, key=LEVELS.index), fields, not fields or bool(ANY_FIELD.search(sentence)),
                      bool(re.search(r"\bor\b[^.;]{0,60}\bexperience\b|\bequivalent\b[^.;]{0,30}\bexperience\b", sentence, re.I)),
                      bool(re.search(r"\b2[:.]1\b|\bupper second\b", sentence, re.I)), sentence)
    return None


def _after_degree(sentence: str) -> str:
    """'Engineering degree in computer science' is about computer science."""
    place = re.search(r"\b(?:in|fields such as|disciplines? such as)\b(.*)", sentence, re.I)
    return place[1] if place else sentence
