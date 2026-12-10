"""Add Google Search Console connections, metrics, and weekly reports tables.

Revision ID: 0003_gsc_and_reports
Revises: 0002_spider_schema
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_gsc_and_reports"
down_revision: str | None = "0002_spider_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gsc_connections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("property_url", sa.String(length=512), nullable=True),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=False),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_properties", sa.JSON(), nullable=False),
        sa.Column("sync_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_gsc_connections_client_id"),
        "gsc_connections",
        ["client_id"],
        unique=True,
    )

    op.create_table(
        "gsc_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("metric_date", sa.Date(), nullable=False),
        sa.Column("query", sa.String(length=512), nullable=False),
        sa.Column("page", sa.String(length=1024), nullable=False),
        sa.Column("device", sa.String(length=32), nullable=False),
        sa.Column("country", sa.String(length=16), nullable=False),
        sa.Column("clicks", sa.Integer(), nullable=False),
        sa.Column("impressions", sa.Integer(), nullable=False),
        sa.Column("ctr", sa.Float(), nullable=False),
        sa.Column("position", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["connection_id"], ["gsc_connections.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id",
            "metric_date",
            "query",
            "page",
            "device",
            "country",
            name="uq_gsc_metric_dimensions",
        ),
    )
    op.create_index(op.f("ix_gsc_metrics_client_id"), "gsc_metrics", ["client_id"], unique=False)
    op.create_index(
        op.f("ix_gsc_metrics_connection_id"),
        "gsc_metrics",
        ["connection_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_gsc_metrics_metric_date"),
        "gsc_metrics",
        ["metric_date"],
        unique=False,
    )
    op.create_index(op.f("ix_gsc_metrics_page"), "gsc_metrics", ["page"], unique=False)
    op.create_index(op.f("ix_gsc_metrics_query"), "gsc_metrics", ["query"], unique=False)

    op.create_table(
        "weekly_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("previous_start", sa.Date(), nullable=False),
        sa.Column("previous_end", sa.Date(), nullable=False),
        sa.Column("summary_data", sa.JSON(), nullable=False),
        sa.Column("opportunities", sa.JSON(), nullable=False),
        sa.Column("problems", sa.JSON(), nullable=False),
        sa.Column("ai_executive_summary", sa.Text(), nullable=False),
        sa.Column("action_items", sa.JSON(), nullable=False),
        sa.Column("markdown_body", sa.Text(), nullable=False),
        sa.Column("sent_channels", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_weekly_reports_client_id"),
        "weekly_reports",
        ["client_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_weekly_reports_client_id"), table_name="weekly_reports")
    op.drop_table("weekly_reports")
    op.drop_index(op.f("ix_gsc_metrics_query"), table_name="gsc_metrics")
    op.drop_index(op.f("ix_gsc_metrics_page"), table_name="gsc_metrics")
    op.drop_index(op.f("ix_gsc_metrics_metric_date"), table_name="gsc_metrics")
    op.drop_index(op.f("ix_gsc_metrics_connection_id"), table_name="gsc_metrics")
    op.drop_index(op.f("ix_gsc_metrics_client_id"), table_name="gsc_metrics")
    op.drop_table("gsc_metrics")
    op.drop_index(op.f("ix_gsc_connections_client_id"), table_name="gsc_connections")
    op.drop_table("gsc_connections")
