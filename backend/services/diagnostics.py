"""Remembering errors, so that a problem can be looked up afterwards.

They are kept in data/errors.jsonl on this computer and never sent anywhere. Keys
from .env, email addresses and the home folder are removed before writing.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import traceback
from pathlib import Path

from jobhunt_core.storage import now

KEEP = 200
SECRET = re.compile(r"KEY|PASSWORD|SECRET|TOKEN|APP_ID", re.I)
EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}")


def scrub(text: str) -> str:
    for name, value in os.environ.items():
        if len(value) > 5 and SECRET.search(name):
            text = text.replace(value, f"[{name}]")
    return EMAIL.sub("[email]", text.replace(str(Path.home()), "~").replace(Path.home().as_posix(), "~"))


class ErrorLog(logging.Handler):
    """A log handler that keeps the last errors in a file. The same error in a row is counted, not repeated."""

    def __init__(self, path: Path):
        super().__init__(logging.ERROR)
        self.path, self._lock = path, threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            error = record.exc_info[1] if record.exc_info else None
            detail = "".join(traceback.format_exception(error)) if error else ""
            self.add("server", f"{type(error).__name__}: {error}" if error else record.getMessage(), detail)
        except Exception:  # a problem with the log must never cause another one
            self.handleError(record)

    def add(self, where: str, message: str, detail: str = "") -> None:
        entry = {"at": now(), "where": where[:200], "message": scrub(message)[:500], "detail": scrub(detail)[-4000:], "count": 1}
        with self._lock:
            entries = self._read()
            if entries and all(entries[-1][name] == entry[name] for name in ("where", "message")):
                entry["count"] = entries.pop()["count"] + 1
            self.path.parent.mkdir(parents=True, exist_ok=True)
            partial = self.path.with_suffix(".part")
            partial.write_text("".join(json.dumps(item) + "\n" for item in [*entries, entry][-KEEP:]), encoding="utf-8")
            partial.replace(self.path)

    def recent(self) -> list:
        with self._lock:
            return self._read()[::-1]

    def clear(self) -> None:
        with self._lock:
            self.path.unlink(missing_ok=True)

    def _read(self) -> list:
        entries = []
        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                entries.append(json.loads(line))
        except (OSError, ValueError):
            pass
        return entries
