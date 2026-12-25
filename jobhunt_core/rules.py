"""Deciding what to hide, and reading what an advert says about sponsorship.

Two kinds of mistake are possible and they are not equally bad:
  * showing a job you cannot get costs you a minute of reading
  * hiding a job you could get costs you the job, and you never find out
So a job is only hidden on clear evidence. Everything else is shown with a label.
"""

from __future__ import annotations

import re

from .config import Settings
from .text import sentences

OFFERS, REFUSES, DOUBTFUL, UNCLEAR = "offers", "refuses", "doubtful", "unclear"

# Up to 60 characters inside one clause. Stopping at commas and at words such as
# "we" or "if" keeps "don't worry, we sponsor visas" from reading as a refusal.
GAP = r"(?:(?!\b(?:we|if|but|as|whether)\b)[^,.;:]){0,60}?"
VISA_WORDS = r"(?:visa|visas|work|employment|company|skilled|worker|immigration|permit|tier\s?2|uk|any|future)"

REFUSAL_PATTERNS = [re.compile(pattern, re.I) for pattern in (
    # "we cannot sponsor", "does not currently offer visa sponsorship", "unable to sponsor"
    rf"\b(?:cannot|can\s?not|can't|won't|(?:will|do|does|did|is|are|am|may|must|should|would)(?:\s+not|n't)"
    rf"|not\s+(?:able|eligible|in\s+a\s+position|currently|offering|providing)|unable|ineligible)\b{GAP}\bsponsor",
    # "no visa sponsorship"
    rf"\bno\s+(?:{VISA_WORDS}\s+){{0,3}}sponsorship",
    # "sponsorship is not available", "visa sponsorship: no"
    rf"\bsponsorship\b{GAP}\b(?:not\b(?!\s+(?:a\b|an\b|only|limited|hesitate|worry))|isn't|unavailable|cannot|can't)",
    r"\bsponsorship(?:\s+(?:available|offered|provided))?\s*[:?]\s*(?:no|none|not)\b",
    # "no plans to sponsor"
    rf"\bno\s+(?:plans?|intention|ability|option|budget|licen[cs]e)\s+to\b{GAP}\bsponsor",
    # "no need for sponsorship"
    r"\bno\s+(?:need|requirement)\s+for\s+(?:\w+\s+){0,2}sponsorship",
    # "work visas are not supported"
    r"\bvisas?\s+(?:is|are|can)\s*(?:not|n't)\s+(?:be\s+)?(?:supported|sponsored|provided|offered)",
    # "applications requiring sponsorship will be rejected"
    rf"\bsponsorship\b{GAP}\b(?:rejected|declined|disregarded|unsuccessful)\b",
    # "do not apply if you need sponsorship"
    r"\bnot\s+apply\s+(?:if|unless)\b[^.;]{0,40}\bsponsor",
    # "able to work in the UK without sponsorship"
    rf"\bwithout\b{GAP}\bsponsor",
)]
CITIZENS_ONLY = re.compile(
    r"\b(?:must\s+(?:be|hold)|only\s+(?:open\s+to|accept\w*)|(?:open|restricted|limited)\s+(?:only\s+)?to|sole)\b"
    r"[^,.;]{0,40}\b(?:british|uk)\s+(?:citizen|national|passport)"
    r"|\b(?:british|uk)\s+(?:citizen|national)s?(?:hip)?\s+(?:only|(?:is\s+)?required)\b", re.I)
OTHER_ROUTE = re.compile(r"\bor\b.{0,80}\b(?:right\s+to\s+work|visa|work\s+permit|eligible)", re.I)
UNRESTRICTED = re.compile(
    r"\b(?:unrestricted|permanent|indefinite)\s+(?:right|leave|permission|authori[sz]ation)\s+to\s+(?:work|remain)", re.I)

OFFER_PATTERNS = [re.compile(pattern, re.I) for pattern in (
    # "we sponsor visas", "we can offer visa sponsorship", "happy to sponsor"
    r"\b(?:we|can|will|do|able\s+to|happy\s+to|open\s+to)\s+(?:(?!ask|if)[\w']+\s+){0,3}?sponsor",
    # "visa sponsorship is available", "sponsorship may be provided"
    r"\bsponsorship\s+(?:(?:is|are|may\s+be|can\s+be|will\s+be)\s+)?"
    r"(?:available|offered|provided|possible|considered|supported|where)",
    r"\bsponsorship(?:\s+(?:available|offered|provided))?\s*[:?]\s*(?:yes|available)\b",
)]
# "we are a licensed sponsor", "we'll support your visa application", "full visa support"
VISA_HELP = re.compile(
    r"\b(?:licen[cs]ed|approved|registered)\s+(?:visa\s+)?sponsor\b|\b(?:hold|have)\s+a\s+sponsor(?:ship)?\s+licen[cs]e\b"
    r"|\bsponsors\s+(?:\w+\s+){0,5}visas?\b"
    r"|\b(?:support|cover|arrange|pay\s+for|help\s+with)\s+(?:your|the|a)\s+(?:\w+\s+){0,2}visa\b"
    r"|\bvisa\s+support\b", re.I)
VISA_CONTEXT = re.compile(r"\b(?:visas?|skilled\s+workers?|work\s+permits?|immigration|relocat\w+)\b", re.I)
# "we sponsor your ACA exams", "proud to sponsor the marathon"
OTHER_SPONSORSHIP = re.compile(
    r"\b(?:exams?|qualifications?|certifications?|stud(?:y|ies)|events?|charit\w+|sports?"
    r"|marathon|conferences?|executive|deals?|shirt|brand)\b", re.I)
NOT_NEEDED = re.compile(r"\b(?:no|not|cannot|can't|without|don't|doesn't|isn't)\b", re.I)
ASKING = re.compile(r"\b(?:need|needs|require|requires|requiring|whether|please)\b|\?", re.I)


def read_sponsorship(text: str) -> tuple:
    """Return (status, the sentence that decided it).

    'unclear' is the honest answer for most adverts: they do not mention it.
    """
    refusal = offer = doubt = ""
    for sentence in sentences(text.replace("\u2019", "'")):
        if _is_refusal(sentence):
            refusal = refusal or sentence
        elif CITIZENS_ONLY.search(sentence) and not OTHER_ROUTE.search(sentence):
            refusal = refusal or sentence
        elif UNRESTRICTED.search(sentence):
            doubt = doubt or sentence
        elif _is_offer(sentence):
            offer = offer or sentence
    if refusal and offer:  # it says both, so a person has to read it
        return DOUBTFUL, _short(refusal)
    if refusal:
        return REFUSES, _short(refusal)
    if doubt:
        return DOUBTFUL, _short(doubt)
    if offer:
        return OFFERS, _short(offer)
    return UNCLEAR, ""


def _is_other_sponsorship(sentence: str) -> bool:
    return bool(OTHER_SPONSORSHIP.search(sentence) and not VISA_CONTEXT.search(sentence))


def _is_refusal(sentence: str) -> bool:
    # "Can you work here without sponsorship?" is an application question, not a refusal.
    if sentence.endswith("?") or _is_other_sponsorship(sentence):
        return False
    return any(pattern.search(sentence) for pattern in REFUSAL_PATTERNS)


def _is_offer(sentence: str) -> bool:
    if sentence.endswith("?") or _is_other_sponsorship(sentence):
        return False
    if VISA_HELP.search(sentence) and not NOT_NEEDED.search(sentence):
        return True
    if any(pattern.search(sentence) for pattern in OFFER_PATTERNS):
        # A bare "we sponsor" could be about anything, "sponsorship" is a visa word.
        return bool(VISA_CONTEXT.search(sentence) or re.search(r"\bsponsorship\b", sentence, re.I))
    # An item in a benefits list: "Pension, visa sponsorship, 28 days of holiday"
    in_a_list = re.search(r"(?:^|[,:]\s*)visa\s+sponsorship\s*(?:$|[,.])", sentence, re.I)
    return bool(in_a_list and not ASKING.search(sentence))


def _short(sentence: str, limit: int = 200) -> str:
    return sentence if len(sentence) <= limit else sentence[:limit - 3].rstrip() + "..."


NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
YEARS = re.compile(
    r"\b(\d{1,2}|" + "|".join(NUMBER_WORDS) + r")\s*(\+|plus|or\s+more)?\s*(?:(?:-|to|\u2013)\s*\d{1,2}\s*\+?\s*)?"
    r"(?:years?|yrs?)\b", re.I)
ABOUT_THE_COMPANY = re.compile(
    r"\b(?:our\s+(?:\w+\s+){0,2}(?:founders?|team|company|clients|leaders\w*|business)|we(?:\s+have|'ve)\s+(?:been|over|more\s+than|\d)|as\s+a\s+company"
    r"|in\s+business|history|heritage|established|founded|trading)\b", re.I)


def years_required(text: str) -> tuple:
    """Return (years, sentence) for the largest experience requirement found."""
    best = (0, "")
    for sentence in sentences(text):
        if ABOUT_THE_COMPANY.search(sentence):
            continue
        for match in YEARS.finditer(sentence):
            years = NUMBER_WORDS.get(match[1].lower()) or int(match[1])
            before, after = sentence[:match.start()], sentence[match.end():]
            demanding = match[2] or re.search(r"\b(?:minimum|at\s+least|min\.?)\b[^,.;]{0,20}$", before, re.I)
            if (demanding or re.match(r"[^,.;]{0,50}\bexperience\b", after, re.I)) and years > best[0]:
                best = (years, _short(sentence))
    return best


def contains_word(phrase: str, text: str) -> bool:
    """Whole words only, so 'sales' does not match 'Salesforce'."""
    return bool(re.search(rf"(?<!\w){re.escape(phrase)}s?(?!\w)", text, re.I))


def reason_to_hide(job: dict, settings: Settings) -> str:
    """Return why this job should be hidden, or '' to keep it."""
    for phrase in settings.title_exclusions:
        if contains_word(phrase, job["title"]):
            return f"title contains '{phrase}'"
    for sentence in sentences(job["description"]):
        for phrase in settings.body_exclusions:
            # "no security clearance required" is good news, not a reason to hide
            if contains_word(phrase, sentence) and not NOT_NEEDED.search(sentence):
                return f"advert says: {_short(sentence)}"
    years, sentence = years_required(job["description"])
    if years > settings.max_years:
        return f"wants {years}+ years: {sentence}"
    if settings.need_sponsorship and job.get("sponsorship") == REFUSES:
        return f"no sponsorship: {job['sponsorship_note']}"
    return ""


def label_sponsorship(job: dict) -> None:
    job["sponsorship"], job["sponsorship_note"] = read_sponsorship(job["description"])
