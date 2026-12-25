"""Understanding an email about an application.

You paste an email or open a saved one, and get a suggestion. Nothing is connected
to a mailbox, nothing is stored, and nothing changes until you press the button.
docs/EMAIL.md describes how Gmail could provide the same Message later.
"""

from __future__ import annotations

import email
import re
from dataclasses import dataclass
from datetime import date, datetime
from email import policy
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt_core.register import tidy
from jobhunt_core.text import sentences, strip_html

from ..models import Job
from .applications import STAGES, applied_dates

LIMIT = 50_000


@dataclass
class Message:
    subject: str
    sender: str
    text: str
    sent: date | None = None


class MailSource(Protocol):
    """Anything that can provide messages. A mailbox connection would implement this, read only."""

    def recent(self, since: date) -> list[Message]: ...


# Checked in this order: a rejection often thanks you for applying, and an offer often mentions the interview.
KINDS = [
    ("rejected", "Rejection", r"\b(?:unfortunately|regret|unsuccessful|not (?:be )?(?:progress\w*|proceed\w*|moving|taking|successful|selected|able to offer)|other candidates|decided not to|won't be (?:progress|proceed|mov)\w*"
                              r"|position has (?:now )?been filled)\b"),
    ("offer", "Offer", r"\b(?:pleased to offer|delighted to offer|offer you (?:the|a)|offer of employment|formal offer|job offer|your offer (?:letter|pack))\b"),
    ("assessment", "Assessment", r"\b(?:online (?:assessment|test)|coding (?:test|challenge|assessment|exercise)|hackerrank|codility|codesignal|take[\s-]home|technical (?:test|assessment|task)|aptitude|psychometric|(?:numerical|verbal|deductive|inductive|logical|abstract) reasoning|situational judge?ment|invit\w+ (?:you )?to (?:(?:take|complete|sit) )?(?:an?|the|your|our)(?: following)? (?:\w+ )?(?:assessments?|tests?)|complete (?:the|an|your) (?:assessment|test))\b"),
    ("interview", "Interview invitation", r"\b(?:invite you (?:to|for)|(?:like|love|want) to (?:invite|arrange|schedule|set up|speak|chat|meet)|(?:phone|video|telephone|first|second|final|technical)[\s-](?:stage )?(?:interview|call|screen)|interview (?:on|at|with|slot|invitation)"
                                          r"|book (?:a|your) (?:slot|time|interview)|your availability)\b"),
    ("applied", "Application received", r"\b(?:(?:received|receipt of) your application|thank(?:s| you) for (?:applying|your application|submitting)|application (?:has been )?(?:received|submitted)|successfully (?:applied|submitted))\b"),
]
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DAY = re.compile(r"\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:,?\s+(20\d\d))?|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d\d))?"
                 r"|(\d{1,2})/(\d{1,2})/(20\d\d)|(20\d\d)-(\d\d)-(\d\d))\b", re.I)
TIME = re.compile(r"\b(?:(\d{1,2})[:.](\d\d)\s*(am|pm)?|(\d{1,2})\s*(am|pm))\b", re.I)


def parse(raw: str) -> Message:
    """Read pasted text, or a saved .eml file with its headers."""
    raw = raw[:LIMIT]
    if re.match(r"(?:[A-Za-z-]+:.*\r?\n(?:[ \t].*\r?\n)*){2,}\r?\n", raw) and re.search(r"^(?:from|subject):", raw, re.I | re.M):
        message = email.message_from_string(raw, policy=policy.default)
        body = message.get_body(preferencelist=("plain", "html"))
        text = body.get_content() if body else ""
        when = message["date"].datetime.date() if message["date"] and getattr(message["date"], "datetime", None) else None
        return Message(str(message["subject"] or ""), str(message["from"] or ""), strip_html(text) if body and body.get_content_type() == "text/html" else text, when)
    subject = re.search(r"^subject:\s*(.+)$", raw, re.I | re.M)
    sender = re.search(r"^from:\s*(.+)$", raw, re.I | re.M)
    return Message(subject[1].strip() if subject else "", sender[1].strip() if sender else "", raw)


def understand(session: Session, message: Message) -> dict:
    """What the email says, which application it is about, and what to change."""
    lines = [message.subject, *sentences(re.split(r"\n\s*(?:>|On .{5,80} wrote:|-{3,} ?Original)", message.text)[0])]  # leave out quoted replies
    kind, label, evidence = "", "Not recognised", ""
    for name, title, pattern in KINDS:
        if line := next((line for line in lines if re.search(pattern, line, re.I)), ""):
            kind, label, evidence = name, title, line[:300]
            break
    found = _matches(session, message)
    when = _when(lines, message.sent or date.today()) if kind in ("interview", "assessment") else None
    current = found[0]["stage"] if found else ""
    order = {stage: place for place, stage in enumerate(STAGES)}
    # An old confirmation must not move an application backwards.
    useful = bool(kind) and (not current or kind == "rejected" or order.get(kind, 0) > order.get(current, -1)) and current not in ("rejected", "withdrawn")
    return {"kind": kind, "label": label, "evidence": evidence, "matches": found, "stage": kind if useful else None, "date": when,
            "note": "" if useful or not kind else "This application is already at this stage or further, so there is nothing to change."}


def _matches(session: Session, message: Message) -> list:
    """Applications whose employer and title appear in the email, the most likely first."""
    text = f" {tidy_text(f'{message.subject} {message.sender} {message.text}')} "
    sent, found = applied_dates(session), []
    for job in session.scalars(select(Job).where(Job.status.in_(STAGES))):
        company, score = tidy(job.company or ""), 0
        if company and (f" {company} " in text or company.replace(" ", "") in text.replace(" ", "")[:400]):
            score += 3
        words = {word for word in tidy_text(job.title).split() if len(word) > 3}
        score += 2 * len({word for word in words if f" {word} " in text}) / (len(words) or 1)
        if score >= 2.5:
            found.append((score, sent.get(job.uid, ""), {"uid": job.uid, "title": job.title, "company": job.company or "", "stage": job.status}))
    return [item for _, _, item in sorted(found, key=lambda item: (item[0], item[1]), reverse=True)][:5]


def tidy_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _when(lines: list, sent: date) -> str | None:
    """The first date in the email that is not in the past, with its time if there is one."""
    for line in lines:
        for match in DAY.finditer(line):
            if match[7]:
                day, month, year = int(match[7]), int(match[8]), int(match[9])
            elif match[10]:
                year, month, day = int(match[10]), int(match[11]), int(match[12])
            else:
                day, month = int(match[1] or match[5]), MONTHS.index((match[2] or match[4]).lower()[:3]) + 1
                year = int(match[3] or match[6] or sent.year)
            try:
                found = date(year, month, day)
                if found < sent and not (match[3] or match[6] or match[9] or match[10]):
                    found = found.replace(year=sent.year + 1)  # "5 January", written in December
            except ValueError:
                continue
            if found < sent:
                continue
            clock = TIME.search(line, match.end()) or TIME.search(line)
            if clock:
                hour, minute = int(clock[1] or clock[4]), int(clock[2] or 0)
                half = (clock[3] or clock[5] or "").lower()
                hour = hour % 12 + 12 if half == "pm" else hour % 12 if half == "am" else hour
                if hour < 24 and minute < 60:
                    return datetime(found.year, found.month, found.day, hour, minute).isoformat(timespec="minutes")
            return found.isoformat()
    return None
