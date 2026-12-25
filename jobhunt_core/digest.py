"""The daily Markdown digest, and emailing it."""

from __future__ import annotations

import os
import re
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from . import register
from .config import env
from .rules import DOUBTFUL, OFFERS

GROUPS = [
    ("Sponsorship offered in the advert", lambda job: job["sponsorship"] == OFFERS),
    ("Advert says nothing, employer has a sponsor licence",
     lambda job: job["sponsorship"] != DOUBTFUL and job["licence"] == register.LICENSED),
    ("Sponsorship unknown, ask before spending time on it", lambda job: job["sponsorship"] != DOUBTFUL),
    ("Doubtful, read the wording first", lambda job: True),
]
HIDDEN_SHOWN = 40


def sponsorship_lines(job) -> list:
    lines = []
    if job["sponsorship"] == OFFERS:
        lines.append(f"Sponsorship: offered. \"{job['sponsorship_note']}\"")
    elif job["sponsorship"] == DOUBTFUL:
        lines.append(f"Sponsorship: doubtful. \"{job['sponsorship_note']}\"")
    elif not job["full_text"]:
        lines.append("Sponsorship: not mentioned, but this board only gives the start of the advert. Check the full page.")
    else:
        lines.append("Sponsorship: not mentioned anywhere in the advert.")
    lines.append({
        register.LICENSED: f"Sponsor register: listed as {job['licence_name']}.",
        register.SIMILAR: f"Sponsor register: no exact match. Similar names: {job['licence_name']}.",
        register.NOT_FOUND: "Sponsor register: not found under this name. It may be listed under its legal name.",
        register.AGENCY: "Sponsor register: this is a recruiter, so ask who the employer is.",
    }.get(job["licence"], "Sponsor register: not checked."))
    return lines


def job_lines(job, need_sponsorship: bool) -> list:
    badge = f"{job['score']}/10" if job["score"] else "not scored"
    facts = [job["location"], job["salary"], f"posted {job['posted']}" if job["posted"] else "",
             f"closes {job['closes']}" if job["closes"] else "", job["source"]]
    lines = [f"### {job['title']} at {job['company'] or 'unnamed employer'} ({badge})", "",
             f"- {' | '.join(fact for fact in facts if fact)}"]
    if job["verdict"]:
        lines.append(f"- {job['verdict']}")
    if need_sponsorship:
        lines += [f"- {line}" for line in sponsorship_lines(job)]
    if job["pitch"]:
        lines.append(f"- Possible opening line: {job['pitch']}")
    return lines + [f"- [Open the advert]({job['url']})", f"- UID: `{job['uid']}`", ""]


def write(path: Path, jobs: list, follow_ups: list, problems: list, need_sponsorship: bool) -> Path:
    """Write every job first seen today, so a second run adds to the file and never empties it."""
    shown = sorted((job for job in jobs if job["status"] != "filtered"), key=lambda job: -(job["score"] or 0))
    hidden = [job for job in jobs if job["status"] == "filtered"]
    lines = [f"# Job digest, {datetime.now():%d %B %Y}", "",
             f"{len(shown)} new roles to look at. {len(hidden)} hidden by the filters.", ""]
    if problems:
        lines += ["**Something went wrong, so this list may be incomplete:**", ""]
        lines += [f"- {problem}" for problem in problems] + [""]
    if follow_ups:
        lines += ["## No reply yet, consider a follow-up", ""]
        lines += [f"- {job['title']} at {job['company']}, applied {job['applied_at'][:10]} (`{job['uid']}`)"
                  for job in follow_ups] + [""]
    remaining = shown
    for heading, belongs in GROUPS if need_sponsorship else [("New roles", lambda job: True)]:
        group = [job for job in remaining if belongs(job)]
        remaining = [job for job in remaining if not belongs(job)]
        if group:
            lines += [f"## {heading} ({len(group)})", ""]
            for job in group:
                lines += job_lines(job, need_sponsorship)
    if hidden:
        lines += ["## Hidden by the filters", "", "Skim this now and then. If a good job is in here, a rule is too strict.", ""]
        lines += [f"- [{job['title']}]({job['url']}) at {job['company']}: {job['verdict']}" for job in hidden[:HIDDEN_SHOWN]]
        if len(hidden) > HIDDEN_SHOWN:
            lines.append(f"- and {len(hidden) - HIDDEN_SHOWN} more, see `--list filtered`")
        lines.append("")
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def save_letter(folder: Path, job, letter: str) -> Path:
    folder.mkdir(exist_ok=True)
    name = re.sub(r"[^a-z0-9]+", "-", f"{job['company']}-{job['title']}".lower()).strip("-")[:70]
    path = folder / f"{datetime.now():%Y-%m-%d}-{name}.md"
    count = 2
    while path.exists():  # keep a draft you may already have edited
        path = folder / f"{datetime.now():%Y-%m-%d}-{name}-{count}.md"
        count += 1
    path.write_text(f"# {job['title']}, {job['company']}\n\n{letter}\n", encoding="utf-8")
    return path


def check_email_settings() -> None:
    needed = ["SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_TO"]
    missing = [name for name in needed if not env(name)]
    if missing:
        raise ValueError(f"--email needs these in .env: {', '.join(missing)}")


def send(path: Path) -> None:
    message = EmailMessage()
    message["Subject"] = f"Job digest, {datetime.now():%d %B %Y}"
    message["From"], message["To"] = env("SMTP_FROM"), env("SMTP_TO")
    message.set_content(path.read_text(encoding="utf-8"))
    try:
        with smtplib.SMTP(env("SMTP_HOST"), int(env("SMTP_PORT", "587")), timeout=30) as server:
            server.starttls()
            server.login(env("SMTP_USERNAME"), os.environ["SMTP_PASSWORD"])
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        raise RuntimeError(f"the digest is saved, but the email failed: {error}") from error
