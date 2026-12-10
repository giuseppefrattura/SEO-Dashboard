"""Add autonomous content agent tables (sources, templates, runs, cards, connectors).

Revision ID: 0004_content_agent
Revises: 0003_gsc_and_reports
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_content_agent"
down_revision: str | None = "0003_gsc_and_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discovery_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("url_or_query", sa.String(length=2048), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("auto_publish", sa.Boolean(), nullable=False),
        sa.Column("schedule_cron", sa.String(length=64), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_discovery_sources_client_id"),
        "discovery_sources",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_discovery_sources_source_type"),
        "discovery_sources",
        ["source_type"],
        unique=False,
    )

    op.create_table(
        "card_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("schema_type", sa.String(length=80), nullable=False),
        sa.Column("fields_schema", sa.JSON(), nullable=False),
        sa.Column("prompt_instructions", sa.Text(), nullable=False),
        sa.Column("output_format", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_card_templates_client_id"),
        "card_templates",
        ["client_id"],
        unique=False,
    )

    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("template_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_step", sa.String(length=64), nullable=False),
        sa.Column("items_discovered", sa.Integer(), nullable=False),
        sa.Column("cards_created", sa.Integer(), nullable=False),
        sa.Column("tokens_used", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("logs", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["discovery_sources.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["template_id"], ["card_templates.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_agent_runs_client_id"), "agent_runs", ["client_id"], unique=False)
    op.create_index(op.f("ix_agent_runs_status"), "agent_runs", ["status"], unique=False)

    op.create_table(
        "content_cards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("template_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("relevance_score", sa.Float(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("slug", sa.String(length=300), nullable=False),
        sa.Column("meta_title", sa.String(length=160), nullable=False),
        sa.Column("meta_description", sa.String(length=320), nullable=False),
        sa.Column("structured_fields", sa.JSON(), nullable=False),
        sa.Column("markdown_body", sa.Text(), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=False),
        sa.Column("json_ld", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("categories", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("internal_links", sa.JSON(), nullable=False),
        sa.Column("published_url", sa.String(length=2048), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_id"], ["discovery_sources.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["template_id"], ["card_templates.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_content_cards_client_id"),
        "content_cards",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_content_cards_source_fingerprint"),
        "content_cards",
        ["source_fingerprint"],
        unique=False,
    )
    op.create_index(op.f("ix_content_cards_status"), "content_cards", ["status"], unique=False)

    op.create_table(
        "publish_connectors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("connector_type", sa.String(length=40), nullable=False),
        sa.Column("endpoint_url", sa.String(length=2048), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_publish_connectors_client_id"),
        "publish_connectors",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_publish_connectors_connector_type"),
        "publish_connectors",
        ["connector_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_publish_connectors_connector_type"), table_name="publish_connectors")
    op.drop_index(op.f("ix_publish_connectors_client_id"), table_name="publish_connectors")
    op.drop_table("publish_connectors")
    op.drop_index(op.f("ix_content_cards_status"), table_name="content_cards")
    op.drop_index(op.f("ix_content_cards_source_fingerprint"), table_name="content_cards")
    op.drop_index(op.f("ix_content_cards_client_id"), table_name="content_cards")
    op.drop_table("content_cards")
    op.drop_index(op.f("ix_agent_runs_status"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_client_id"), table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index(op.f("ix_card_templates_client_id"), table_name="card_templates")
    op.drop_table("card_templates")
    op.drop_index(op.f("ix_discovery_sources_source_type"), table_name="discovery_sources")
    op.drop_index(op.f("ix_discovery_sources_client_id"), table_name="discovery_sources")
    op.drop_table("discovery_sources")
