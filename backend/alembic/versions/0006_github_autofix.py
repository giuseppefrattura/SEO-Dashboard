"""Add github_repo_connections and autofix_jobs tables for AI Auto-Fix on GitHub.

Revision ID: 0006_github_autofix
Revises: 0005_v1_1_features
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_github_autofix"
down_revision: str | None = "0005_v1_1_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "github_repo_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "client_id",
            sa.Uuid(),
            sa.ForeignKey("clients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "site_id",
            sa.Uuid(),
            sa.ForeignKey("sites.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("repo_full_name", sa.String(length=255), nullable=False),
        sa.Column(
            "default_branch",
            sa.String(length=120),
            nullable=False,
            server_default="master",
        ),
        sa.Column("encrypted_token", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "framework_hint",
            sa.String(length=32),
            nullable=False,
            server_default="auto",
        ),
        sa.Column("content_root", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("public_root", sa.String(length=255), nullable=False, server_default=""),
        sa.Column(
            "auto_merge_low_risk",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "require_ci_pass",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "merge_method",
            sa.String(length=16),
            nullable=False,
            server_default="squash",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_github_repo_connections_client_id",
        "github_repo_connections",
        ["client_id"],
    )

    op.create_table(
        "autofix_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "client_id",
            sa.Uuid(),
            sa.ForeignKey("clients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repo_connection_id",
            sa.Uuid(),
            sa.ForeignKey("github_repo_connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=40), nullable=False, server_default="manual"),
        sa.Column("source_ref_id", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="onpage_meta"),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("target_url", sa.String(length=2048), nullable=False, server_default=""),
        sa.Column("problem_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("target_files", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("branch_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("pr_number", sa.Integer(), nullable=True),
        sa.Column("pr_url", sa.String(length=2048), nullable=False, server_default=""),
        sa.Column("commit_sha", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("revert_commit_sha", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("ci_status", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("unified_diff", sa.Text(), nullable=False, server_default=""),
        sa.Column("ai_explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_autofix_jobs_client_id", "autofix_jobs", ["client_id"])
    op.create_index(
        "ix_autofix_jobs_repo_connection_id",
        "autofix_jobs",
        ["repo_connection_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_autofix_jobs_repo_connection_id", table_name="autofix_jobs")
    op.drop_index("ix_autofix_jobs_client_id", table_name="autofix_jobs")
    op.drop_table("autofix_jobs")
    op.drop_index("ix_github_repo_connections_client_id", table_name="github_repo_connections")
    op.drop_table("github_repo_connections")
