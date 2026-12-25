"""Opening the database, and upgrading it safely."""

from __future__ import annotations

import contextlib
import sqlite3
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from jobhunt_core import storage

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{self.path.as_posix()}", connect_args={"timeout": 30})
        event.listen(self.engine, "connect", _enforce_foreign_keys)
        self.session = sessionmaker(self.engine, expire_on_commit=False)

    def migrate(self) -> Path | None:
        """Bring the database up to date. Returns the backup file, if one was needed."""
        config = Config()
        config.set_main_option("script_location", MIGRATIONS.as_posix())
        with self.engine.connect() as connection:
            current = MigrationContext.configure(connection).get_current_revision()
        if current == ScriptDirectory.from_config(config).get_current_head():
            return None
        backup = self._backup()
        # The command line owns the first two tables, so let it create or upgrade them.
        with contextlib.closing(storage.connect(self.path)):
            pass
        with self.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        return backup

    def _backup(self) -> Path | None:
        with contextlib.closing(sqlite3.connect(self.path)) as source:
            if not source.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                return None  # nothing to lose
            folder = self.path.parent / "data" / "backups"
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{self.path.stem}-{datetime.now():%Y%m%d-%H%M%S}.db"
            with contextlib.closing(sqlite3.connect(target)) as copy:
                source.backup(copy)
        return target

    def close(self) -> None:
        self.engine.dispose()


def _enforce_foreign_keys(connection, _record) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
