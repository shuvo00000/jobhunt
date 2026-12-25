"""Cleaning up text from job boards."""

from __future__ import annotations

import html
import re
from datetime import datetime

BLOCK_TAGS = re.compile(r"</?(?:p|div|br|li|ul|ol|h[1-6]|tr|table|section)\b[^>]*>", re.I)


def strip_html(value: str | None) -> str:
    """Turn advert HTML into plain text, with one line per paragraph or bullet.

    Greenhouse sends its HTML escaped (&lt;p&gt;), so unescape before removing
    tags. Line breaks are kept because the sponsorship rules read one sentence
    at a time, and bullet points rarely end in a full stop.
    """
    text = value or ""
    if "&lt;" in text:
        text = html.unescape(text)
    text = BLOCK_TAGS.sub("\n", text)
    text = re.sub(r"<[^<>]+>", " ", text)
    text = html.unescape(text).replace("\u00a0", " ").replace("\u2019", "'")
    lines = (re.sub(r"\s+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def sentences(text: str) -> list:
    # No \s* around the bullets: every part is stripped below, and it made long runs of spaces very slow.
    parts = re.split(r"(?<=[.!?;])\s+|\n+|[\u2022\u00b7\u25cf]", text)
    return [part.strip() for part in parts if part and part.strip()]


def iso_date(value) -> str:
    """Return YYYY-MM-DD from the formats the boards use, or '' if there is no date."""
    if isinstance(value, (int, float)) and value > 0:  # Lever: milliseconds
        return datetime.fromtimestamp(value / 1000).strftime("%Y-%m-%d")
    text = str(value or "")
    if re.match(r"\d{4}-\d{2}-\d{2}", text):
        return text[:10]
    uk = re.match(r"(\d{2})/(\d{2})/(\d{4})", text)  # Reed: day/month/year
    return f"{uk[3]}-{uk[2]}-{uk[1]}" if uk else ""


def no_long_dashes(text: str) -> str:
    """Models like long dashes. Swap them for commas in anything you might send."""
    return re.sub(r"\s*[\u2014\u2013]\s*(?=\D)", ", ", text)
