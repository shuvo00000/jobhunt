"""Alembic entry point. The application calls this through backend.db.Database.migrate.

To write a new migration, change models.py and run:
    python -m backend.make_migration "what changed"
"""

from alembic import context

from backend.models import Base

connection = context.config.attributes["connection"]
context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
with context.begin_transaction():
    context.run_migrations()
