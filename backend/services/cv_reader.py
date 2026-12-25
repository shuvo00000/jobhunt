"""Turning the text of a CV into suggestions for the profile.

Nothing here is saved. Layouts differ too much for this to be always right, so the
person checks every field first. Text is copied as it is and never reworded.

A language model was tried for this too. It lost employers and dates that these
rules find, so it is not used, and an uploaded CV is never sent to one.
"""

from __future__ import annotations

import re

from .requirements import DEGREES
from .skills import canonical, skills_in

SECTIONS = {
    "summary": r"(?:personal |professional |career )?(?:summary|profile|statement|objective)|about(?: me)?",
    "employment": r"(?:(?:work|professional|relevant|employment|career|other|additional) )*(?:experience|employment|history)|work",
    "education": r"education(?: (?:and|&) (?:training|qualifications))?|academic (?:background|history|qualifications)|qualifications",
    "projects": r"(?:(?:personal|academic|university|key|selected|technical|relevant|software) )*projects?",
    "skills": r"(?:(?:technical|key|core|it|professional|relevant) )*(?:skills|competencies|technologies)(?: (?:and|&) \w+)?|tech(?:nical)? stack",
    "certifications": r"(?:certifications?|certificates?|licen[cs]es|courses)(?: (?:and|&) \w+)*",
    "achievements": r"(?:achievements?|awards?|honou?rs)(?: (?:and|&) \w+)*",
    "other": r"(?:hobbies|interests|languages|references?|referees|volunteering|publications|activities)(?:(?: and| &|,) \w+)*",
}
BULLET = re.compile(r"^\s*(?:[\u2022\u25cf\u25aa\u25e6\u2023\u00b7\uf0b7*\u2013-]|o(?=\s))\s*")
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DAY = rf"(?:{MONTH}\s*,?\s*)?(?:\d{{1,2}}/)?(?:19|20)\d\d"
DATES = re.compile(rf"\(?\b(?:{DAY}\s*(?:-|\u2013|\u2014|to|until)\s*(?:{DAY}|present|current|now|ongoing)|(?:expected\s+|since\s+)?{DAY})\b\)?", re.I)
JOB_WORD = re.compile(r"\b(?:engineer|developer|intern\w*|assistant|analyst|manager|tutor|teacher|support|technician|consultant|associate|designer|administrator"
                      r"|researcher|barista|advis[eo]r|cashier|supervisor|lead|officer|trainee|apprentice|ambassador|volunteer|worker|specialist)\b", re.I)
PLACE_OF_STUDY = re.compile(r"\b(?:university|college|school|institute|academy|polytechnic|sixth form)\b", re.I)
GRADE = re.compile(r"\b(?:first[\s-]class(?: honours)?|1st|2[:.][12]|upper second(?:[\s-]class)?|lower second(?:[\s-]class)?|distinction|merit"
                   r"|(?:c?gpa:?\s*)\d(?:\.\d+)?(?:\s*/\s*\d(?:\.\d+)?)?|\d(?:\.\d+)?\s*/\s*4(?:\.0+)?|[A-E]\*?(?:\s*,?\s*[A-E]\*?){2,})(?!\w)", re.I)
QUALIFICATION = re.compile(rf"{'|'.join(pattern for _, pattern in DEGREES)}|\b(?:a[\s-]levels?|gcses?|btec)\b", re.I)
# The lengths are limited because a long run of letters would otherwise take minutes to read.
EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}")
PHONE = re.compile(r"(?<![\w/])\+?\(?\d[\d\s()-]{8,16}\d(?!\w)")
LINK = re.compile(r"(?<![\w-])(?:https?://)?(?:www\.)?[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}(?:/[\w./~%-]{0,200})?", re.I)
LIMIT = 4500


def read_cv(text: str) -> dict:
    """Suggestions in the shape of the profile. Anything that was not found is left out."""
    top, sections = split_sections(text)
    found = {**contact(top or text.split("\n")[:8]), "summary": " ".join(BULLET.sub("", line) for line in sections.get("summary", []))[:LIMIT]}
    found["skills"] = _skills(sections.get("skills", []), text)
    found["projects"] = [_project(block) for block in _blocks(sections.get("projects", []))]
    found["employment"] = [_job(block) for block in _blocks(sections.get("employment", []))]
    found["education"] = [_study(block) for block in _blocks(sections.get("education", []), QUALIFICATION)]
    for name in ("certifications", "achievements"):
        found[name] = [BULLET.sub("", line)[:200] for line in sections.get(name, [])][:20]
    return {name: value for name, value in found.items() if value}


def split_sections(text: str) -> tuple:
    top, sections, current = [], {}, None
    for line in text.split("\n"):
        heading = re.sub(r"[^a-z& ,]+", " ", line.lower()).strip()
        name = next((name for name, pattern in SECTIONS.items() if re.fullmatch(pattern, heading)), None) if len(line) < 45 else None
        if name:
            current = sections.setdefault(name, [])
        elif line.strip():
            (top if current is None else current).append(line.strip())
    return top, sections


def contact(lines: list) -> dict:
    text = "\n".join(lines)
    found = {}
    if email := EMAIL.search(text):
        found["email"] = email[0]
    if phone := PHONE.search(text):
        found["phone"] = phone[0].strip()
    links = [link for link in LINK.findall(EMAIL.sub(" ", text)) if re.search(r"\.(?:com|io|dev|org|net|uk|me|co|app)\b", link, re.I)]
    if links:
        best = next((link for link in links if re.search(r"github|linkedin", link, re.I)), links[0]).rstrip(".")
        found["website"] = best if best.lower().startswith("http") else f"https://{best}"
    for line in lines[:4]:
        words = re.split(r"\s+", line.split("|")[0].strip())
        if 2 <= len(words) <= 5 and all(re.fullmatch(r"[^\W\d_][^\W\d_.'\u2019-]*\.?", word) for word in words) and not re.search(r"\b(?:curriculum|vitae|resume|cv)\b", line, re.I):
            found["name"] = " ".join(words)
            break
    return found


def _skills(lines: list, text: str) -> list:
    listed = []
    for line in lines:
        line = re.sub(r"^[A-Za-z &/]{3,30}:\s*", "", BULLET.sub("", line))  # "Languages: Python, SQL"
        listed += [item.strip(" .:") for item in re.split(r"[,;|\u2022\u00b7]|\s{2,}", line)]
    own = [canonical(item) for item in listed if 0 < len(item) <= 30 and len(item.split()) <= 3]
    return list(dict.fromkeys([*own, *sorted(skills_in(text) - set(own))]))[:80]


def _blocks(lines: list, starts: re.Pattern | None = None) -> list:
    """Split a section into entries. A new one starts at a plain line after some detail, or at a line with dates.

    `starts` marks what every entry has only one of, such as the name of a degree.
    """
    blocks: list = []
    detail = False
    for line in lines:
        is_detail = _is_detail(line) or (bool(blocks) and line[:1].islower())
        has_dates = bool(DATES.search(line)) and not is_detail
        dated = bool(blocks) and any(DATES.search(other) for other in blocks[-1])
        another = starts is not None and bool(blocks) and bool(starts.search(line)) and any(starts.search(other) for other in blocks[-1])
        if not blocks or (not is_detail and (detail or another or (has_dates and dated))):
            blocks.append([line])
            detail = False
        else:
            blocks[-1].append(line)
        detail = detail or is_detail
    return blocks[:30]


def _is_detail(line: str) -> bool:
    """A bullet, a long line, or a sentence. Headings are short and do not end with a full stop."""
    return bool(BULLET.match(line)) or len(line) > 110 or (line.endswith(".") and len(line.split()) > 4)


def _parts(block: list) -> tuple:
    """Split an entry into the pieces of its heading, its dates, and the detail below."""
    heading, detail = [], []
    for place, line in enumerate(block):
        (heading if not _is_detail(line) and place < 3 and not detail else detail).append(line)
    found = [match[0].strip("() ") for line in heading for match in DATES.finditer(line)]
    pieces = [re.sub(r"\(\s*\)", "", piece).strip(" ,") for line in heading for piece in re.split(r"\s*(?:\||\t|\s[\u2013\u2014-]\s|,\s|\bat\b)\s*", DATES.sub(" | ", line))]
    return [piece for piece in pieces if piece], " to ".join(found[:1]), detail


def tidy(lines: list) -> str:
    """Join lines that a PDF broke in the middle of a sentence, and keep one point per line."""
    points: list = []
    for line in lines:
        text = BULLET.sub("", line).strip()
        if points and not BULLET.match(line) and (text[:1].islower() or not re.search(r"[.!?:]$", points[-1])):
            points[-1] += f" {text}"
        elif text:
            points.append(text)
    return "\n".join(points)[:LIMIT]


def _project(block: list) -> dict:
    pieces, _, detail = _parts(block)
    heading = pieces[0] if pieces else BULLET.sub("", block[0])
    link = next((item for item in LINK.findall(" ".join(block)) if re.search(r"github\.com/|gitlab\.com/|https?://", item)), "")
    rest = [piece for piece in pieces[1:] if not skills_in(piece) and piece not in link]
    return {"name": heading[:200], "description": tidy([*rest, *detail]), "skills": sorted(skills_in("\n".join(block))),
            "url": link if not link or link.startswith("http") else f"https://{link}"}


def _job(block: list) -> dict:
    pieces, dates, detail = _parts(block)
    title = next((piece for piece in pieces if JOB_WORD.search(piece)), pieces[0] if pieces else BULLET.sub("", block[0]))
    others = [piece for piece in pieces if piece != title]
    return {"title": title[:200], "employer": (others[0] if others else "Employer not found")[:200], "dates": dates[:200],
            "description": tidy(detail), "skills": sorted(skills_in("\n".join(block)))}


def _study(block: list) -> dict:
    text = "\n".join(block)
    heading, _, detail = _parts(block)
    level = next((name for name, pattern in reversed(DEGREES) if re.search(pattern, text, re.I)), None)
    if not level:
        level = "school" if re.search(r"\b(?:a[\s-]levels?|gcses?|btec|sixth form|high school|secondary)\b", text, re.I) else "other"
    subject = re.search(r"(?:\b(?:b\.?sc|b\.?eng|b\.?a|m\.?sc|m\.?eng|ph\.?d|bachelor\w*|master\w*)\b(?:'s)?[^\n,|]{0,30}?(?:\bin\b|\(hons?\)|\bof (?:science|engineering|arts) in\b)|\bdegree in\b)\s*:?\s*([^\n,|(\u2013\u2014]+)", text, re.I) \
        or re.search(r"\b(?:b\.?sc|b\.?eng|m\.?sc|m\.?eng|ph\.?d)\b\.?\s+([A-Z][^\n,|(\u2013\u2014]+)", text, re.I)
    years = [int(year) for year in re.findall(r"\b((?:19|20)\d\d)\b", "\n".join(line for line in block if DATES.search(line)))]
    grade = GRADE.search(text)
    institution = next((piece for piece in heading if PLACE_OF_STUDY.search(piece)), "")
    detail = [line for line in detail if line.strip(" .") != (grade[0].strip() if grade else "")]
    detail += [line for line in block if line not in detail and re.search(r"\b(?:modules?|dissertation|thesis|coursework|subjects?)\b|\ba[\s-]levels?:", line, re.I)]
    return {"institution": institution[:200], "level": level, "subject": re.split(r"\s-\s", DATES.sub("", subject[1]))[0].strip(" -.")[:200] if subject else "",
            "grade": grade[0].strip()[:200] if grade else "", "end_year": max(years) if years else None, "details": tidy(detail)}
