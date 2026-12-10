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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class GscConnection(Base):
    """Stores an OAuth 2.0 Google Search Console connection for a client."""

    __tablename__ = "gsc_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    property_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    encrypted_refresh_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    available_properties: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    sync_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    metrics: Mapped[list["GscMetric"]] = relationship(
        back_populates="connection",
        cascade="all, delete-orphan",
    )


class GscMetric(Base):
    """Daily Google Search Console performance metric row stored for long-term history."""

    __tablename__ = "gsc_metrics"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "metric_date",
            "query",
            "page",
            "device",
            "country",
            name="uq_gsc_metric_dimensions",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("gsc_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    query: Mapped[str] = mapped_column(String(512), nullable=False, default="", index=True)
    page: Mapped[str] = mapped_column(String(1024), nullable=False, default="", index=True)
    device: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    country: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    impressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ctr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    position: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    connection: Mapped["GscConnection"] = relationship(back_populates="metrics")


class WeeklyReport(Base):
    """Generated weekly SEO & Search Console report with archive, AI summary, and export data."""

    __tablename__ = "weekly_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    previous_start: Mapped[date] = mapped_column(Date, nullable=False)
    previous_end: Mapped[date] = mapped_column(Date, nullable=False)
    summary_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    opportunities: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    problems: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    ai_executive_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    action_items: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    markdown_body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sent_channels: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    share_token: Mapped[str | None] = mapped_column(
        String(128), nullable=True, unique=True, index=True
    )
    share_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
