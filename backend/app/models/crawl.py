import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class CrawlJob(Base):
    """Represents a technical SEO spider crawl run for a client/site."""

    __tablename__ = "crawl_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    start_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    urls_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    urls_crawled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issues_critical: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issues_warning: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issues_info: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_clusters_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    pages: Mapped[list["CrawledPage"]] = relationship(
        back_populates="crawl",
        cascade="all, delete-orphan",
    )
    issues: Mapped[list["CrawlIssue"]] = relationship(
        back_populates="crawl",
        cascade="all, delete-orphan",
    )
    duplicate_clusters: Mapped[list["DuplicateCluster"]] = relationship(
        back_populates="crawl",
        cascade="all, delete-orphan",
    )
    keyword_gap_analyses: Mapped[list["KeywordGapAnalysis"]] = relationship(
        back_populates="crawl",
        cascade="all, delete-orphan",
    )


class CrawledPage(Base):
    """Stores extracted technical SEO metrics and content fingerprints for a crawled URL."""

    __tablename__ = "crawled_pages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    crawl_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("crawl_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False, index=True)
    final_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discovered_from: Mapped[str] = mapped_column(String(32), nullable=False, default="crawl")

    status_code: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    ttfb_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    redirect_chain: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    canonical_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    title: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    title_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    meta_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_description_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    meta_robots: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_noindex: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_nofollow: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rendered_with_js: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    headings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    h1_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    internal_links_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    external_links_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    broken_links_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inlinks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_orphan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    images_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    images_missing_alt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    json_ld_types: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    simhash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    top_keywords: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    outbound_links: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    crawled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    crawl: Mapped["CrawlJob"] = relationship(back_populates="pages")


class CrawlIssue(Base):
    """Technical SEO issue detected for a crawled URL or across the site."""

    __tablename__ = "crawl_issues"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    crawl_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("crawl_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("crawled_pages.id", ondelete="CASCADE"), nullable=True, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    crawl: Mapped["CrawlJob"] = relationship(back_populates="issues")


class DuplicateCluster(Base):
    """Cluster of exact or near-duplicate URLs detected during a crawl."""

    __tablename__ = "duplicate_clusters"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    crawl_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("crawl_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cluster_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    similarity: Mapped[float] = mapped_column(Float, nullable=False)
    canonical_candidate_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    urls: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    crawl: Mapped["CrawlJob"] = relationship(back_populates="duplicate_clusters")


class KeywordGapAnalysis(Base):
    """Stores keyword gap matrix, cannibalization, and thin-content findings for a crawl."""

    __tablename__ = "keyword_gap_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    crawl_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("crawl_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    competitor_domains: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    target_keywords: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    gap_matrix: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    cannibalization: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    thin_content_opportunities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    crawl: Mapped["CrawlJob"] = relationship(back_populates="keyword_gap_analyses")
