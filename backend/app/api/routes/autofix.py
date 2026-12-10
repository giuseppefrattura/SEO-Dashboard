"""API routes for GitHub repository connections and AI Auto-Fix PR lifecycle."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, computed_field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    AuthUser,
    assert_client_access,
    decrypt_value,
    encrypt_value,
    get_current_auth_user,
)
from app.models.autofix import AutoFixJob, GitHubRepoConnection
from app.models.client import Client
from app.modules.autofix.github_client import GitHubAPIError, GitHubClient
from app.modules.autofix.service import (
    build_problem_context,
    close_autofix_job,
    merge_autofix_job,
    refresh_and_maybe_automerge_job,
    revert_autofix_job,
    run_autofix_job,
)

DbSession = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(prefix="/autofix", tags=["autofix"])


# ---------------------------------------------------------------------------
# Helpers & Schemas
# ---------------------------------------------------------------------------


async def _require_client(
    db: AsyncSession,
    auth_user: AuthUser,
    client_id: uuid.UUID,
    write: bool = False,
) -> Client:
    await assert_client_access(db, auth_user, client_id, write=write)
    client = (await db.execute(select(Client).where(Client.id == client_id))).scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


async def _enqueue_autofix(job_id: uuid.UUID, background_tasks: BackgroundTasks) -> None:
    settings = get_settings()
    try:
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await pool.enqueue_job("execute_autofix_job", str(job_id))
            return
        finally:
            await pool.aclose()
    except Exception:
        background_tasks.add_task(run_autofix_job, job_id)


class GitHubRepoCreate(BaseModel):
    client_id: uuid.UUID
    site_id: uuid.UUID | None = None
    repo_full_name: str = Field(min_length=3, max_length=255)
    default_branch: str = Field(default="master", min_length=1, max_length=120)
    token: str = Field(min_length=4, max_length=500)
    framework_hint: str = Field(
        default="auto",
        pattern="^(auto|html|hugo|astro|jekyll|eleventy)$",
    )
    content_root: str = Field(default="", max_length=255)
    public_root: str = Field(default="", max_length=255)
    auto_merge_low_risk: bool = False
    require_ci_pass: bool = True
    merge_method: str = Field(default="squash", pattern="^(squash|merge|rebase)$")


class GitHubRepoUpdate(BaseModel):
    default_branch: str | None = Field(default=None, min_length=1, max_length=120)
    token: str | None = Field(default=None, min_length=4, max_length=500)
    framework_hint: str | None = Field(
        default=None,
        pattern="^(auto|html|hugo|astro|jekyll|eleventy)$",
    )
    content_root: str | None = Field(default=None, max_length=255)
    public_root: str | None = Field(default=None, max_length=255)
    auto_merge_low_risk: bool | None = None
    require_ci_pass: bool | None = None
    merge_method: str | None = Field(default=None, pattern="^(squash|merge|rebase)$")
    is_active: bool | None = None


class GitHubRepoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    site_id: uuid.UUID | None
    repo_full_name: str
    default_branch: str
    encrypted_token: str = Field(exclude=True)
    framework_hint: str
    content_root: str
    public_root: str
    auto_merge_low_risk: bool
    require_ci_pass: bool
    merge_method: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def has_token(self) -> bool:
        return bool(self.encrypted_token)


class AutoFixJobCreate(BaseModel):
    client_id: uuid.UUID
    repo_connection_id: uuid.UUID | None = None
    source_type: str = Field(
        default="manual",
        pattern=(
            "^(crawl_issue|watchdog_alert|gsc_problem|gsc_opportunity|"
            "ai_visibility|keyword_gap|manual)$"
        ),
    )
    source_ref_id: str = Field(default="", max_length=128)
    category: str = Field(
        default="",
        pattern="^(|onpage_meta|root_files|technical_code|content_seo)$",
    )
    target_url: str = Field(default="", max_length=2048)
    problem_summary: str = Field(default="", max_length=4000)


class AutoFixMergeRequest(BaseModel):
    force: bool = False


class AutoFixJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    repo_connection_id: uuid.UUID
    source_type: str
    source_ref_id: str
    category: str
    risk_level: str
    target_url: str
    problem_summary: str
    target_files: list
    status: str
    branch_name: str
    pr_number: int | None
    pr_url: str
    commit_sha: str
    revert_commit_sha: str
    ci_status: str
    unified_diff: str
    ai_explanation: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Repository Connection Routes
# ---------------------------------------------------------------------------


@router.get("/repos", response_model=list[GitHubRepoResponse])
async def list_repos(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> list[GitHubRepoConnection]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
        (
            await db.execute(
                select(GitHubRepoConnection)
                .where(GitHubRepoConnection.client_id == client_id)
                .order_by(GitHubRepoConnection.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


@router.post("/repos", response_model=GitHubRepoResponse, status_code=status.HTTP_201_CREATED)
async def create_repo(
    payload: GitHubRepoCreate,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> GitHubRepoConnection:
    await _require_client(db, auth_user, payload.client_id, write=True)
    repo_name = payload.repo_full_name.strip().strip("/")
    if "/" not in repo_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="repo_full_name must be in 'owner/repo' format",
        )
    conn = GitHubRepoConnection(
        client_id=payload.client_id,
        site_id=payload.site_id,
        repo_full_name=repo_name,
        default_branch=payload.default_branch.strip(),
        encrypted_token=encrypt_value(payload.token.strip()),
        framework_hint=payload.framework_hint,
        content_root=payload.content_root.strip(),
        public_root=payload.public_root.strip(),
        auto_merge_low_risk=payload.auto_merge_low_risk,
        require_ci_pass=payload.require_ci_pass,
        merge_method=payload.merge_method,
        is_active=True,
    )
    db.add(conn)
    await db.commit()
    await db.refresh(conn)
    return conn


@router.patch("/repos/{repo_id}", response_model=GitHubRepoResponse)
async def update_repo(
    repo_id: uuid.UUID,
    payload: GitHubRepoUpdate,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> GitHubRepoConnection:
    conn = await db.get(GitHubRepoConnection, repo_id)
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    await assert_client_access(db, auth_user, conn.client_id, write=True)

    for field in (
        "default_branch",
        "framework_hint",
        "content_root",
        "public_root",
        "auto_merge_low_risk",
        "require_ci_pass",
        "merge_method",
        "is_active",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(conn, field, val.strip() if isinstance(val, str) else val)

    if payload.token is not None:
        conn.encrypted_token = encrypt_value(payload.token.strip())

    await db.commit()
    await db.refresh(conn)
    return conn


@router.delete("/repos/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repo(
    repo_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> Response:
    conn = await db.get(GitHubRepoConnection, repo_id)
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    await assert_client_access(db, auth_user, conn.client_id, write=True)
    await db.delete(conn)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/repos/{repo_id}/test")
async def test_repo_connection(
    repo_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> dict:
    conn = await db.get(GitHubRepoConnection, repo_id)
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    await assert_client_access(db, auth_user, conn.client_id, write=True)
    token = decrypt_value(conn.encrypted_token) if conn.encrypted_token else ""
    gh = GitHubClient(token, conn.repo_full_name)
    try:
        info = await gh.verify_access()
        branch_sha = await gh.get_branch_sha(conn.default_branch)
    except GitHubAPIError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub connection test failed: {exc}",
        ) from exc
    return {
        "ok": True,
        "full_name": info["full_name"],
        "default_branch": conn.default_branch,
        "head_sha": branch_sha,
        "permissions": info.get("permissions", {}),
    }


# ---------------------------------------------------------------------------
# Auto-Fix Jobs Routes
# ---------------------------------------------------------------------------


@router.get("/jobs", response_model=list[AutoFixJobResponse])
async def list_autofix_jobs(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[AutoFixJob]:
    await _require_client(db, auth_user, client_id, write=False)
    rows = (
        (
            await db.execute(
                select(AutoFixJob)
                .where(AutoFixJob.client_id == client_id)
                .order_by(desc(AutoFixJob.created_at))
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


@router.get("/jobs/{job_id}", response_model=AutoFixJobResponse)
async def get_autofix_job(
    job_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AutoFixJob:
    job = await db.get(AutoFixJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AutoFix job not found")
    await assert_client_access(db, auth_user, job.client_id, write=False)
    return job


@router.post("/jobs", response_model=AutoFixJobResponse, status_code=status.HTTP_201_CREATED)
async def create_autofix_job(
    payload: AutoFixJobCreate,
    background_tasks: BackgroundTasks,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AutoFixJob:
    await _require_client(db, auth_user, payload.client_id, write=True)

    repo: GitHubRepoConnection | None = None
    if payload.repo_connection_id is not None:
        repo = await db.get(GitHubRepoConnection, payload.repo_connection_id)
        if repo is None or repo.client_id != payload.client_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Repository connection not found for this client",
            )
    else:
        repo = (
            await db.execute(
                select(GitHubRepoConnection)
                .where(
                    GitHubRepoConnection.client_id == payload.client_id,
                    GitHubRepoConnection.is_active.is_(True),
                )
                .order_by(GitHubRepoConnection.created_at.desc())
            )
        ).scalar_one_or_none()

    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collega prima un repository GitHub attivo in AI Auto-Fix.",
        )

    cat, target_url, summary = await build_problem_context(
        db=db,
        client_id=payload.client_id,
        source_type=payload.source_type,
        source_ref_id=payload.source_ref_id,
        custom_prompt=payload.problem_summary,
        target_url=payload.target_url,
        category=payload.category,
    )

    job = AutoFixJob(
        client_id=payload.client_id,
        repo_connection_id=repo.id,
        source_type=payload.source_type,
        source_ref_id=payload.source_ref_id,
        category=cat,
        target_url=target_url,
        problem_summary=summary,
        status="pending",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    await _enqueue_autofix(job.id, background_tasks)
    return job


@router.post("/jobs/{job_id}/sync-ci", response_model=AutoFixJobResponse)
async def sync_job_ci(
    job_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AutoFixJob:
    job = await db.get(AutoFixJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AutoFix job not found")
    await assert_client_access(db, auth_user, job.client_id, write=True)
    try:
        return await refresh_and_maybe_automerge_job(db, job)
    except GitHubAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/merge", response_model=AutoFixJobResponse)
async def merge_job(
    job_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
    payload: AutoFixMergeRequest | None = None,
) -> AutoFixJob:
    job = await db.get(AutoFixJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AutoFix job not found")
    await assert_client_access(db, auth_user, job.client_id, write=True)
    try:
        return await merge_autofix_job(db, job, force=bool(payload.force if payload else False))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GitHubAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/close", response_model=AutoFixJobResponse)
async def close_job(
    job_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AutoFixJob:
    job = await db.get(AutoFixJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AutoFix job not found")
    await assert_client_access(db, auth_user, job.client_id, write=True)
    try:
        return await close_autofix_job(db, job)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GitHubAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/revert", response_model=AutoFixJobResponse)
async def revert_job(
    job_id: uuid.UUID,
    db: DbSession,
    auth_user: Annotated[AuthUser, Depends(get_current_auth_user)],
) -> AutoFixJob:
    job = await db.get(AutoFixJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AutoFix job not found")
    await assert_client_access(db, auth_user, job.client_id, write=True)
    try:
        return await revert_autofix_job(db, job)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GitHubAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
