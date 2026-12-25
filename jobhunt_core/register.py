"""Looking employers up on the Home Office register of licensed sponsors.

Most adverts never mention sponsorship. Whether the employer holds a licence is
the next best clue: with no licence, they cannot sponsor anyone.
"""

from __future__ import annotations

import csv
import re
import time
import unicodedata
from pathlib import Path

from .net import RequestFailed, request_bytes, request_json

PAGE = "https://www.gov.uk/api/content/government/publications/register-of-licensed-sponsors-workers"
MAX_AGE_DAYS = 7

LICENSED, SIMILAR, NOT_FOUND, AGENCY, UNKNOWN = "licensed", "similar", "not found", "agency", ""

LEGAL_ENDINGS = {"ltd", "limited", "plc", "llp", "lp", "inc", "llc", "uk", "co", "company", "corp", "corporation",
                 "gmbh", "group"}
TRADING_AS = re.compile(r"\b(?:t/a|t/as|trading\s+as)\b", re.I)
RECRUITER = re.compile(r"\b(?:recruit\w*|resourcing|staffing|talent|personnel|employment\s+agency|headhunt\w*)\b", re.I)


def tidy(name: str) -> str:
    """'MONZO BANK LTD.' and 'Monzo Bank Limited' both become 'monzo bank'."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z0-9]+", " ", plain.replace("&", " and ").replace("'", "")).split()
    while len(words) > 1 and words[-1] in LEGAL_ENDINGS:
        words.pop()
    return " ".join(words)


def download(path: Path) -> None:
    """Find today's CSV through GOV.UK's content API, because its address changes daily."""
    attachments = request_json(PAGE).get("details", {}).get("attachments", [])
    links = [item["url"] for item in attachments if str(item.get("url", "")).lower().endswith(".csv")]
    if not links:
        raise RequestFailed("GOV.UK did not list a CSV file")
    raw = request_bytes(links[0], timeout=120)
    if b"Organisation Name" not in raw[:500]:
        raise RequestFailed("the GOV.UK file does not look like the sponsor register")
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".part")  # a broken download must not replace a good file
    partial.write_bytes(raw)
    partial.replace(path)


def refresh(path: Path, force: bool = False) -> str:
    """Download the register when it is missing or a week old. Returns a problem, or ''."""
    fresh = path.exists() and time.time() - path.stat().st_mtime < MAX_AGE_DAYS * 86400
    if fresh and not force:
        return ""
    try:
        print("  downloading the sponsor register from GOV.UK")
        download(path)
        return ""
    except RequestFailed as error:
        using = "using the older copy" if path.exists() else "employers were not checked"
        return f"Sponsor register: {error} ({using})"


class Register:
    """Names of employers licensed for the Skilled Worker route, ready to search."""

    def __init__(self, names):
        self.by_name, self.by_first_word = {}, {}
        for name in names:
            for part in [name] + TRADING_AS.split(name):
                key = tidy(part)
                if key and key not in self.by_name:
                    self.by_name[key] = name.strip()
                    self.by_first_word.setdefault(key.split()[0], []).append(key)

    @classmethod
    def load(cls, path: Path):
        if not path.exists():
            return None
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as file:
            return cls(
                row["Organisation Name"] for row in csv.DictReader(file)
                if (row.get("Route") or "").strip() == "Skilled Worker" and row.get("Organisation Name")
            )

    def check(self, company: str) -> tuple:
        """Return (status, the matching name or names)."""
        key = tidy(company)
        if not key:
            return NOT_FOUND, ""
        if RECRUITER.search(company):
            # An agency's own licence tells you nothing about the employer behind it.
            return AGENCY, ""
        if key in self.by_name:
            return LICENSED, self.by_name[key]
        # "Monzo" should find "Monzo Bank", but it is only a maybe: a shared
        # first word does not make two companies the same.
        similar = [self.by_name[name] for name in self.by_first_word.get(key.split()[0], [])
                   if name.startswith(key + " ") or key.startswith(name + " ")]
        return (SIMILAR, "; ".join(sorted(similar, key=len)[:3])) if similar else (NOT_FOUND, "")


def label_licence(job: dict, register) -> None:
    job["licence"], job["licence_name"] = register.check(job["company"]) if register else (UNKNOWN, "")
