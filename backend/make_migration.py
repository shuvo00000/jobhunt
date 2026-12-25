"""Write a migration for the current difference between models.py and the last migration."""

import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

from .db import MIGRATIONS, Database

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        database = Database(Path(folder) / "scratch.db")
        database.migrate()
        config = Config()
        config.set_main_option("script_location", MIGRATIONS.as_posix())
        with database.engine.connect() as connection:
            config.attributes["connection"] = connection
            command.revision(config, sys.argv[1], autogenerate=True)
        database.close()
