"""Add v1.1 models: users, RBAC, JS, share tokens, CWV, AI visibility, watchdog, analytics, SERP.

Revision ID: 0005_v1_1_features
Revises: 0004_content_agent
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_v1_1_features"
down_revision: str | None = "0004_content_agent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "crawled_pages",
        sa.Column("rendered_with_js", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "weekly_reports",
        sa.Column("share_token", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "weekly_reports",
        sa.Column("share_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        op.f("ix_weekly_reports_share_token"),
        "weekly_reports",
        ["share_token"],
        unique=True,
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)

    op.create_table(
        "user_client_access",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "client_id", name="uq_user_client_access"),
    )
    op.create_index(
        op.f("ix_user_client_access_client_id"),
        "user_client_access",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_client_access_user_id"),
        "user_client_access",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "pagespeed_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("strategy", sa.String(length=16), nullable=False),
        sa.Column("performance_score", sa.Integer(), nullable=False),
        sa.Column("seo_score", sa.Integer(), nullable=False),
        sa.Column("accessibility_score", sa.Integer(), nullable=False),
        sa.Column("lcp_ms", sa.Float(), nullable=False),
        sa.Column("inp_ms", sa.Float(), nullable=False),
        sa.Column("cls", sa.Float(), nullable=False),
        sa.Column("fcp_ms", sa.Float(), nullable=False),
        sa.Column("ttfb_ms", sa.Float(), nullable=False),
        sa.Column("raw_summary", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_pagespeed_snapshots_client_id"),
        "pagespeed_snapshots",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "ai_visibility_audits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.String(length=512), nullable=False),
        sa.Column("robots_found", sa.Boolean(), nullable=False),
        sa.Column("ai_bot_rules", sa.JSON(), nullable=False),
        sa.Column("llms_txt_found", sa.Boolean(), nullable=False),
        sa.Column("llms_txt_valid", sa.Boolean(), nullable=False),
        sa.Column("llms_txt_excerpt", sa.Text(), nullable=False),
        sa.Column("citation_checks", sa.JSON(), nullable=False),
        sa.Column("geo_score", sa.Integer(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_visibility_audits_client_id"),
        "ai_visibility_audits",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "watchdog_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.String(length=512), nullable=False),
        sa.Column("robots_hash", sa.String(length=64), nullable=False),
        sa.Column("robots_status", sa.Integer(), nullable=False),
        sa.Column("sitemap_status", sa.Integer(), nullable=False),
        sa.Column("sitemap_url_count", sa.Integer(), nullable=False),
        sa.Column("home_status", sa.Integer(), nullable=False),
        sa.Column("home_title", sa.String(length=512), nullable=False),
        sa.Column("home_noindex", sa.Boolean(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_watchdog_snapshots_client_id"),
        "watchdog_snapshots",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "watchdog_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.String(length=512), nullable=False),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("acknowledged", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_watchdog_alerts_client_id"),
        "watchdog_alerts",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "analytics_connections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("site_identifier", sa.String(length=255), nullable=False),
        sa.Column("base_url", sa.String(length=512), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_analytics_connections_client_id"),
        "analytics_connections",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "analytics_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("metric_date", sa.Date(), nullable=False),
        sa.Column("page", sa.String(length=1024), nullable=False),
        sa.Column("sessions", sa.Integer(), nullable=False),
        sa.Column("pageviews", sa.Integer(), nullable=False),
        sa.Column("conversions", sa.Integer(), nullable=False),
        sa.Column("bounce_rate", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["connection_id"], ["analytics_connections.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id", "metric_date", "page", name="uq_analytics_metric_date_page"
        ),
    )
    op.create_index(
        op.f("ix_analytics_metrics_client_id"),
        "analytics_metrics",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analytics_metrics_connection_id"),
        "analytics_metrics",
        ["connection_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analytics_metrics_metric_date"),
        "analytics_metrics",
        ["metric_date"],
        unique=False,
    )

    op.create_table(
        "tracked_keywords",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("keyword", sa.String(length=300), nullable=False),
        sa.Column("target_domain", sa.String(length=255), nullable=False),
        sa.Column("device", sa.String(length=16), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_tracked_keywords_client_id"),
        "tracked_keywords",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "serp_rank_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("keyword_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=True),
        sa.Column("matched_url", sa.String(length=2048), nullable=True),
        sa.Column("serp_features", sa.JSON(), nullable=False),
        sa.Column("top_results", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["keyword_id"], ["tracked_keywords.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_serp_rank_snapshots_checked_at"),
        "serp_rank_snapshots",
        ["checked_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_serp_rank_snapshots_client_id"),
        "serp_rank_snapshots",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_serp_rank_snapshots_keyword_id"),
        "serp_rank_snapshots",
        ["keyword_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_serp_rank_snapshots_keyword_id"), table_name="serp_rank_snapshots")
    op.drop_index(op.f("ix_serp_rank_snapshots_client_id"), table_name="serp_rank_snapshots")
    op.drop_index(op.f("ix_serp_rank_snapshots_checked_at"), table_name="serp_rank_snapshots")
    op.drop_table("serp_rank_snapshots")
    op.drop_index(op.f("ix_tracked_keywords_client_id"), table_name="tracked_keywords")
    op.drop_table("tracked_keywords")
    op.drop_index(op.f("ix_analytics_metrics_metric_date"), table_name="analytics_metrics")
    op.drop_index(op.f("ix_analytics_metrics_connection_id"), table_name="analytics_metrics")
    op.drop_index(op.f("ix_analytics_metrics_client_id"), table_name="analytics_metrics")
    op.drop_table("analytics_metrics")
    op.drop_index(op.f("ix_analytics_connections_client_id"), table_name="analytics_connections")
    op.drop_table("analytics_connections")
    op.drop_index(op.f("ix_watchdog_alerts_client_id"), table_name="watchdog_alerts")
    op.drop_table("watchdog_alerts")
    op.drop_index(op.f("ix_watchdog_snapshots_client_id"), table_name="watchdog_snapshots")
    op.drop_table("watchdog_snapshots")
    op.drop_index(op.f("ix_ai_visibility_audits_client_id"), table_name="ai_visibility_audits")
    op.drop_table("ai_visibility_audits")
    op.drop_index(op.f("ix_pagespeed_snapshots_client_id"), table_name="pagespeed_snapshots")
    op.drop_table("pagespeed_snapshots")
    op.drop_index(op.f("ix_user_client_access_user_id"), table_name="user_client_access")
    op.drop_index(op.f("ix_user_client_access_client_id"), table_name="user_client_access")
    op.drop_table("user_client_access")
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_table("users")
    op.drop_index(op.f("ix_weekly_reports_share_token"), table_name="weekly_reports")
    op.drop_column("weekly_reports", "share_enabled")
    op.drop_column("weekly_reports", "share_token")
    op.drop_column("crawled_pages", "rendered_with_js")
