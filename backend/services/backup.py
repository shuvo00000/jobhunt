"""Copies of everything you have put into JobHunt, as one zip file.

A backup holds the database and your uploaded files. It does not hold .env, so it
has no API keys, but it does have your profile and applications: keep it private.
"""

from __future__ import annotations

import contextlib
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from ..db import Database

NAME = re.compile(r"jobhunt-(?:manual|daily)-\d{8}-\d{6}(?:-\d+)?\.zip")
KEEP_DAILY = 7
STORED = re.compile(r"documents/[0-9a-f]{32}\.(?:pdf|docx)")


class BadBackup(Exception):
    pass


def folder(database: Database) -> Path:
    return database.path.parent / "data" / "backups"


def create(database: Database, kind: str = "manual") -> Path:
    """Write a backup while JobHunt is running. SQLite makes sure that the copy is complete."""
    target = folder(database)
    target.mkdir(parents=True, exist_ok=True)
    stem, number = f"jobhunt-{kind}-{datetime.now():%Y%m%d-%H%M%S}", 0
    while (path := target / f"{stem}{f'-{number}' if number else ''}.zip").exists():
        number += 1
    documents = database.path.parent / "data" / "documents"
    with tempfile.TemporaryDirectory(dir=target) as work:
        copy, partial = Path(work) / "jobs.db", Path(work) / "backup.zip"
        with contextlib.closing(sqlite3.connect(database.path)) as source, contextlib.closing(sqlite3.connect(copy)) as output:
            source.backup(output)
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(copy, "jobs.db")
            for file in sorted(documents.iterdir()) if documents.is_dir() else []:
                archive.write(file, f"documents/{file.name}")
        partial.replace(path)  # so that a backup is either complete or not there
    if kind == "daily":
        for old in [item for item in listed(database) if "-daily-" in item["name"]][KEEP_DAILY:]:
            (target / old["name"]).unlink(missing_ok=True)
    return path


def listed(database: Database) -> list:
    """The newest first."""
    target = folder(database)
    files = [file for file in target.iterdir() if NAME.fullmatch(file.name)] if target.is_dir() else []
    return [{"name": file.name, "size": file.stat().st_size, "at": datetime.fromtimestamp(file.stat().st_mtime).isoformat(timespec="seconds")}
            for file in sorted(files, key=lambda file: file.stat().st_mtime, reverse=True)]


def daily(database: Database) -> bool:
    """Make today's backup if there is something to keep and it was not made yet."""
    recent = next((item for item in listed(database) if "-daily-" in item["name"]), None)
    if recent and recent["at"] > (datetime.now() - timedelta(hours=20)).isoformat():
        return False
    with contextlib.closing(sqlite3.connect(database.path)) as connection:
        if not connection.execute("SELECT 1 FROM jobs UNION ALL SELECT 1 FROM candidate_profile LIMIT 1").fetchone():
            return False
    create(database, "daily")
    return True


def restore(archive_path: Path, database_path: Path) -> Path | None:
    """Put a backup in place. JobHunt must not be running. Returns where the replaced data went."""
    home = database_path.parent
    with tempfile.TemporaryDirectory(dir=home) as work:
        try:
            with zipfile.ZipFile(archive_path) as archive:
                names = archive.namelist()
                if "jobs.db" not in names or any(name != "jobs.db" and not STORED.fullmatch(name) for name in names):
                    raise BadBackup("This is not a JobHunt backup")
                archive.extractall(work)  # every name was checked above
        except (zipfile.BadZipFile, OSError) as error:
            raise BadBackup(f"This file cannot be read: {error}") from None
        with contextlib.closing(sqlite3.connect(Path(work) / "jobs.db")) as connection:
            try:
                healthy = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and connection.execute("SELECT COUNT(*) FROM jobs").fetchone()
            except sqlite3.DatabaseError:
                healthy = False
        if not healthy:
            raise BadBackup("The database in this backup is damaged")
        documents, aside = home / "data" / "documents", None
        if database_path.exists() or documents.exists():
            aside = home / "data" / "backups" / f"replaced-{datetime.now():%Y%m%d-%H%M%S}"
            aside.mkdir(parents=True)
            try:
                for current in (database_path, documents):
                    if current.exists():
                        shutil.move(current, aside / current.name)
            except PermissionError:  # the database is in use, and it is moved first, so nothing has changed
                with contextlib.suppress(OSError):
                    aside.rmdir()
                raise
        shutil.move(Path(work) / "jobs.db", database_path)
        if (Path(work) / "documents").is_dir():
            documents.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(Path(work) / "documents", documents)
    return aside
