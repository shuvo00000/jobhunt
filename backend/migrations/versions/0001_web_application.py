"""Add what the web application needs to the command line's tables.

Everything here is an addition. `jobs` and `history` already exist, because
Database.migrate asks jobhunt_core.storage to create them first.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None

JOB_COLUMNS = [
    ("saved_at", sa.Text), ("last_seen_at", sa.Text), ("sponsorship_checked_at", sa.Text), ("enriched_at", sa.Text),
    ("work_mode", sa.Text), ("level", sa.Text), ("employment_type", sa.Text),
    ("salary_min", sa.Integer), ("salary_max", sa.Integer),
]
JOB_KEY = "jobs.uid"


def upgrade() -> None:
    for name, kind in JOB_COLUMNS:
        op.add_column("jobs", sa.Column(name, kind, nullable=True))
    op.create_index("jobs_first_seen_idx", "jobs", ["first_seen"])
    op.create_index("history_uid_idx", "history", ["uid"])

    op.create_table(
        "applications",
        sa.Column("job_uid", sa.Text, sa.ForeignKey(JOB_KEY), primary_key=True),
        sa.Column("applied_on", sa.Text), sa.Column("deadline", sa.Text), sa.Column("interview_at", sa.Text),
        sa.Column("contact_name", sa.Text), sa.Column("contact_email", sa.Text),
    )
    op.create_table(
        "follow_ups",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_uid", sa.Text, sa.ForeignKey(JOB_KEY), nullable=False),
        sa.Column("due_on", sa.Text, nullable=False), sa.Column("note", sa.Text, nullable=False),
        sa.Column("done_at", sa.Text), sa.Column("created_at", sa.Text, nullable=False),
    )
    op.create_index("ix_follow_ups_job_uid", "follow_ups", ["job_uid"])
    op.create_index("ix_follow_ups_due_on", "follow_ups", ["due_on"])
    op.create_table(
        "activity",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_uid", sa.Text, sa.ForeignKey(JOB_KEY), nullable=False),
        sa.Column("text", sa.Text, nullable=False), sa.Column("at", sa.Text, nullable=False),
    )
    op.create_index("ix_activity_job_uid", "activity", ["job_uid"])
    op.create_table(
        "job_searches",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.Text, nullable=False), sa.Column("terms", sa.JSON, nullable=False),
        sa.Column("location", sa.Text, nullable=False), sa.Column("distance", sa.Integer, nullable=False),
        sa.Column("max_days", sa.Integer, nullable=False), sa.Column("max_years", sa.Integer, nullable=False),
        sa.Column("need_sponsorship", sa.Boolean, nullable=False), sa.Column("sources", sa.JSON, nullable=False),
        sa.Column("greenhouse_boards", sa.JSON, nullable=False), sa.Column("lever_sites", sa.JSON, nullable=False),
        sa.Column("board_titles", sa.JSON, nullable=False), sa.Column("updated_at", sa.Text, nullable=False),
    )
    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("search_id", sa.Integer, sa.ForeignKey("job_searches.id", ondelete="SET NULL")),
        sa.Column("search_name", sa.Text, nullable=False), sa.Column("status", sa.Text, nullable=False),
        sa.Column("started_at", sa.Text, nullable=False), sa.Column("finished_at", sa.Text),
        *[sa.Column(name, sa.Integer, nullable=False, server_default="0")
          for name in ("found", "added", "hidden", "updated", "repeated")],
        sa.Column("problems", sa.JSON, nullable=False),
    )
    op.create_index("ix_discovery_runs_started_at", "discovery_runs", ["started_at"])
    op.create_table(
        "candidate_profile",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("skills", sa.JSON, nullable=False), sa.Column("target_titles", sa.JSON, nullable=False),
        sa.Column("locations", sa.JSON, nullable=False), sa.Column("years_experience", sa.Integer),
        sa.Column("needs_sponsorship", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.Text, nullable=False),
    )


def downgrade() -> None:
    for table in ("candidate_profile", "discovery_runs", "job_searches", "activity", "follow_ups", "applications"):
        op.drop_table(table)
    op.drop_index("history_uid_idx", "history")
    op.drop_index("jobs_first_seen_idx", "jobs")
    for name, _ in JOB_COLUMNS:
        op.drop_column("jobs", name)
