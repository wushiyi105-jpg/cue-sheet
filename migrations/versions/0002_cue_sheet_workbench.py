"""cue sheet workbench

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shows",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("venue", sa.String(120), nullable=False, server_default=""),
        sa.Column("note", sa.String(400), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("show_id", sa.String(32), sa.ForeignKey("shows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(16), nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("color", sa.String(16), nullable=False, server_default="#e2a93b"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="10"),
        sa.UniqueConstraint("show_id", "code", name="uq_role_show_code"),
    )
    op.create_index("ix_roles_show_id", "roles", ["show_id"])
    op.create_table(
        "script_revisions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("show_id", sa.String(32), sa.ForeignKey("shows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("source_name", sa.String(160), nullable=False, server_default=""),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_script_revisions_show_id", "script_revisions", ["show_id"])
    op.create_table(
        "cue_sheet_versions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("show_id", sa.String(32), sa.ForeignKey("shows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("script_revision_id", sa.String(32), sa.ForeignKey("script_revisions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        sa.Column("based_on_id", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("locked_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("show_id", "version_no", name="uq_version_show_no"),
    )
    op.create_index("ix_cue_sheet_versions_show_id", "cue_sheet_versions", ["show_id"])
    op.create_table(
        "cues",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("version_id", sa.String(32), sa.ForeignKey("cue_sheet_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cue_no", sa.String(40), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("act", sa.String(40), nullable=False),
        sa.Column("scene", sa.String(80), nullable=False, server_default=""),
        sa.Column("action", sa.String(200), nullable=False),
        sa.Column("role_code", sa.String(16), nullable=False),
        sa.Column("trigger_text", sa.String(300), nullable=False),
        sa.Column("location", sa.String(120), nullable=False, server_default=""),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("version_id", "cue_no", name="uq_cue_version_no"),
    )
    op.create_index("ix_cues_version_id", "cues", ["version_id"])
    op.create_table(
        "run_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("show_id", sa.String(32), sa.ForeignKey("shows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_id", sa.String(32), sa.ForeignKey("cue_sheet_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("label", sa.String(160), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("cursor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_run_sessions_show_id", "run_sessions", ["show_id"])
    op.create_index("ix_run_sessions_version_id", "run_sessions", ["version_id"])
    op.create_table(
        "run_marks",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("session_id", sa.String(32), sa.ForeignKey("run_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cue_id", sa.String(40), sa.ForeignKey("cues.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("note", sa.String(300), nullable=False, server_default=""),
        sa.Column("marked_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("session_id", "cue_id", name="uq_mark_session_cue"),
    )
    op.create_index("ix_run_marks_session_id", "run_marks", ["session_id"])
    op.create_index("ix_run_marks_cue_id", "run_marks", ["cue_id"])
    op.create_table(
        "run_events",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("session_id", sa.String(32), sa.ForeignKey("run_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cue_id", sa.String(40), sa.ForeignKey("cues.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("note", sa.String(400), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_run_events_session_id", "run_events", ["session_id"])
    op.create_table(
        "assistant_drafts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("show_id", sa.String(32), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("assistant_drafts")
    op.drop_index("ix_run_events_session_id", table_name="run_events")
    op.drop_table("run_events")
    op.drop_index("ix_run_marks_cue_id", table_name="run_marks")
    op.drop_index("ix_run_marks_session_id", table_name="run_marks")
    op.drop_table("run_marks")
    op.drop_index("ix_run_sessions_version_id", table_name="run_sessions")
    op.drop_index("ix_run_sessions_show_id", table_name="run_sessions")
    op.drop_table("run_sessions")
    op.drop_index("ix_cues_version_id", table_name="cues")
    op.drop_table("cues")
    op.drop_index("ix_cue_sheet_versions_show_id", table_name="cue_sheet_versions")
    op.drop_table("cue_sheet_versions")
    op.drop_index("ix_script_revisions_show_id", table_name="script_revisions")
    op.drop_table("script_revisions")
    op.drop_index("ix_roles_show_id", table_name="roles")
    op.drop_table("roles")
    op.drop_table("shows")
