import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class PageSpeedSnapshot(Base):
    """Stores Core Web Vitals & PageSpeed Insights audit results over time."""

    __tablename__ = "pagespeed_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    strategy: Mapped[str] = mapped_column(String(16), nullable=False, default="mobile")
    performance_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seo_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accessibility_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lcp_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    inp_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cls: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fcp_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ttfb_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    raw_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AiVisibilityAudit(Base):
    """Stores AI Bot robots.txt rules, llms.txt validation, and GEO citation checks."""

    __tablename__ = "ai_visibility_audits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(512), nullable=False)
    robots_found: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_bot_rules: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    llms_txt_found: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    llms_txt_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    llms_txt_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    citation_checks: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    geo_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recommendations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class WatchdogSnapshot(Base):
    """Stores latest state of robots.txt, sitemap.xml, and homepage meta for change detection."""

    __tablename__ = "watchdog_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(512), nullable=False)
    robots_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    robots_status: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sitemap_status: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sitemap_url_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    home_status: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    home_title: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    home_noindex: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class WatchdogAlert(Base):
    """Alert generated when Watchdog detects critical changes or outages."""

    __tablename__ = "watchdog_alerts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(512), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="critical")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AnalyticsConnection(Base):
    """External analytics connector configuration (GA4, Plausible, Umami) per client."""

    __tablename__ = "analytics_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # ga4 | plausible | umami
    site_identifier: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AnalyticsMetric(Base):
    """Daily page-level traffic and conversion metrics synced from external analytics."""

    __tablename__ = "analytics_metrics"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "metric_date",
            "page",
            name="uq_analytics_metric_date_page",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("analytics_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    page: Mapped[str] = mapped_column(String(1024), nullable=False, default="/")
    sessions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pageviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conversions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bounce_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class TrackedKeyword(Base):
    """Priority keyword tracked in SERP Rank Tracker for a client."""

    __tablename__ = "tracked_keywords"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    keyword: Mapped[str] = mapped_column(String(300), nullable=False)
    target_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    device: Mapped[str] = mapped_column(String(16), nullable=False, default="desktop")
    location: Mapped[str] = mapped_column(String(120), nullable=False, default="Italy")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class SerpRankSnapshot(Base):
    """Historical SERP ranking check result for a TrackedKeyword."""

    __tablename__ = "serp_rank_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    keyword_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tracked_keywords.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    matched_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    serp_features: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    top_results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
