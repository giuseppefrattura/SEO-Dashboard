"""Add SEO Spider tables (crawl_jobs, crawled_pages, crawl_issues, duplicate_clusters, keyword_gap).

Revision ID: 0002_spider_schema
Revises: 0001_initial_schema
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_spider_schema"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "crawl_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("start_url", sa.String(length=2048), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("urls_discovered", sa.Integer(), nullable=False),
        sa.Column("urls_crawled", sa.Integer(), nullable=False),
        sa.Column("issues_critical", sa.Integer(), nullable=False),
        sa.Column("issues_warning", sa.Integer(), nullable=False),
        sa.Column("issues_info", sa.Integer(), nullable=False),
        sa.Column("duplicate_clusters_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_crawl_jobs_client_id"), "crawl_jobs", ["client_id"], unique=False)
    op.create_index(op.f("ix_crawl_jobs_site_id"), "crawl_jobs", ["site_id"], unique=False)
    op.create_index(op.f("ix_crawl_jobs_status"), "crawl_jobs", ["status"], unique=False)

    op.create_table(
        "crawled_pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("crawl_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("final_url", sa.String(length=2048), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("discovered_from", sa.String(length=32), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("ttfb_ms", sa.Float(), nullable=False),
        sa.Column("redirect_chain", sa.JSON(), nullable=False),
        sa.Column("canonical_url", sa.String(length=2048), nullable=True),
        sa.Column("title", sa.String(length=1024), nullable=True),
        sa.Column("title_length", sa.Integer(), nullable=False),
        sa.Column("meta_description", sa.Text(), nullable=True),
        sa.Column("meta_description_length", sa.Integer(), nullable=False),
        sa.Column("meta_robots", sa.String(length=255), nullable=True),
        sa.Column("is_noindex", sa.Boolean(), nullable=False),
        sa.Column("is_nofollow", sa.Boolean(), nullable=False),
        sa.Column("headings", sa.JSON(), nullable=False),
        sa.Column("h1_count", sa.Integer(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("internal_links_count", sa.Integer(), nullable=False),
        sa.Column("external_links_count", sa.Integer(), nullable=False),
        sa.Column("broken_links_count", sa.Integer(), nullable=False),
        sa.Column("inlinks_count", sa.Integer(), nullable=False),
        sa.Column("is_orphan", sa.Boolean(), nullable=False),
        sa.Column("images_count", sa.Integer(), nullable=False),
        sa.Column("images_missing_alt", sa.Integer(), nullable=False),
        sa.Column("json_ld_types", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("simhash", sa.String(length=32), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("top_keywords", sa.JSON(), nullable=False),
        sa.Column("outbound_links", sa.JSON(), nullable=False),
        sa.Column("crawled_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["crawl_id"], ["crawl_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_crawled_pages_content_hash"),
        "crawled_pages",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_crawled_pages_crawl_id"),
        "crawled_pages",
        ["crawl_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_crawled_pages_is_noindex"),
        "crawled_pages",
        ["is_noindex"],
        unique=False,
    )
    op.create_index(
        op.f("ix_crawled_pages_is_orphan"),
        "crawled_pages",
        ["is_orphan"],
        unique=False,
    )
    op.create_index(
        op.f("ix_crawled_pages_status_code"),
        "crawled_pages",
        ["status_code"],
        unique=False,
    )
    op.create_index(op.f("ix_crawled_pages_url"), "crawled_pages", ["url"], unique=False)

    op.create_table(
        "crawl_issues",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("crawl_id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=True),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["crawl_id"], ["crawl_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["page_id"], ["crawled_pages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_crawl_issues_code"), "crawl_issues", ["code"], unique=False)
    op.create_index(op.f("ix_crawl_issues_crawl_id"), "crawl_issues", ["crawl_id"], unique=False)
    op.create_index(op.f("ix_crawl_issues_page_id"), "crawl_issues", ["page_id"], unique=False)
    op.create_index(op.f("ix_crawl_issues_severity"), "crawl_issues", ["severity"], unique=False)

    op.create_table(
        "duplicate_clusters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("crawl_id", sa.Uuid(), nullable=False),
        sa.Column("cluster_type", sa.String(length=16), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("canonical_candidate_url", sa.String(length=2048), nullable=False),
        sa.Column("urls", sa.JSON(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["crawl_id"], ["crawl_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_duplicate_clusters_cluster_type"),
        "duplicate_clusters",
        ["cluster_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_duplicate_clusters_crawl_id"), "duplicate_clusters", ["crawl_id"], unique=False
    )

    op.create_table(
        "keyword_gap_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("crawl_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("competitor_domains", sa.JSON(), nullable=False),
        sa.Column("target_keywords", sa.JSON(), nullable=False),
        sa.Column("gap_matrix", sa.JSON(), nullable=False),
        sa.Column("cannibalization", sa.JSON(), nullable=False),
        sa.Column("thin_content_opportunities", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["crawl_id"], ["crawl_jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_keyword_gap_analyses_client_id"),
        "keyword_gap_analyses",
        ["client_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_keyword_gap_analyses_crawl_id"),
        "keyword_gap_analyses",
        ["crawl_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_keyword_gap_analyses_crawl_id"), table_name="keyword_gap_analyses")
    op.drop_index(op.f("ix_keyword_gap_analyses_client_id"), table_name="keyword_gap_analyses")
    op.drop_table("keyword_gap_analyses")
    op.drop_index(op.f("ix_duplicate_clusters_crawl_id"), table_name="duplicate_clusters")
    op.drop_index(op.f("ix_duplicate_clusters_cluster_type"), table_name="duplicate_clusters")
    op.drop_table("duplicate_clusters")
    op.drop_index(op.f("ix_crawl_issues_severity"), table_name="crawl_issues")
    op.drop_index(op.f("ix_crawl_issues_page_id"), table_name="crawl_issues")
    op.drop_index(op.f("ix_crawl_issues_crawl_id"), table_name="crawl_issues")
    op.drop_index(op.f("ix_crawl_issues_code"), table_name="crawl_issues")
    op.drop_table("crawl_issues")
    op.drop_index(op.f("ix_crawled_pages_url"), table_name="crawled_pages")
    op.drop_index(op.f("ix_crawled_pages_status_code"), table_name="crawled_pages")
    op.drop_index(op.f("ix_crawled_pages_is_orphan"), table_name="crawled_pages")
    op.drop_index(op.f("ix_crawled_pages_is_noindex"), table_name="crawled_pages")
    op.drop_index(op.f("ix_crawled_pages_crawl_id"), table_name="crawled_pages")
    op.drop_index(op.f("ix_crawled_pages_content_hash"), table_name="crawled_pages")
    op.drop_table("crawled_pages")
    op.drop_index(op.f("ix_crawl_jobs_status"), table_name="crawl_jobs")
    op.drop_index(op.f("ix_crawl_jobs_site_id"), table_name="crawl_jobs")
    op.drop_index(op.f("ix_crawl_jobs_client_id"), table_name="crawl_jobs")
    op.drop_table("crawl_jobs")
