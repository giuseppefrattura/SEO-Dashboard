import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class GitHubRepoConnection(Base):
    """Stores encrypted GitHub repository configuration for AI Auto-Fix."""

    __tablename__ = "github_repo_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sites.id", ondelete="SET NULL"), nullable=True
    )
    repo_full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(120), nullable=False, default="master")
    encrypted_token: Mapped[str] = mapped_column(Text, nullable=False, default="")
    framework_hint: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    content_root: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    public_root: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    auto_merge_low_risk: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    require_ci_pass: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    merge_method: Mapped[str] = mapped_column(String(16), nullable=False, default="squash")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AutoFixJob(Base):
    """Tracks an AI-generated SEO Auto-Fix PR, unified diff, CI status, and merge/revert state."""

    __tablename__ = "autofix_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repo_connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("github_repo_connections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    source_ref_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="onpage_meta")
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    target_url: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    problem_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_files: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    branch_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    pr_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pr_url: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    revert_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    ci_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    unified_diff: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ai_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
