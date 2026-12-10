"""Orchestration service for AI Auto-Fix on GitHub repositories."""

from __future__ import annotations

import contextlib
import re
import uuid

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.security import decrypt_value
from app.models.autofix import AutoFixJob, GitHubRepoConnection
from app.models.crawl import CrawlIssue, KeywordGapAnalysis
from app.models.gsc import WeeklyReport
from app.models.monitoring import AiVisibilityAudit, WatchdogAlert
from app.modules.autofix.generator import generate_autofix_patch
from app.modules.autofix.github_client import GitHubAPIError, GitHubClient
from app.modules.autofix.resolver import resolve_candidate_files, suggest_new_file_path


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (text or "seo-fix").lower()).strip("-")
    return cleaned[:32] or "seo-fix"


def _infer_category_from_issue(code: str) -> str:
    upper = (code or "").upper()
    if any(k in upper for k in ("HTTP_4XX", "HTTP_5XX", "BROKEN", "SCHEMA", "ORPHAN", "REDIRECT")):
        return "technical_code"
    if any(k in upper for k in ("THIN", "WORD_COUNT", "DUPLICATE")):
        return "content_seo"
    return "onpage_meta"


async def build_problem_context(
    db: AsyncSession,
    client_id: uuid.UUID,
    source_type: str,
    source_ref_id: str = "",
    custom_prompt: str = "",
    target_url: str = "",
    category: str = "",
) -> tuple[str, str, str]:
    """Resolve (category, target_url, problem_summary) from an internal SEO Dashboard entity."""
    resolved_cat = category.strip() or ""
    resolved_url = target_url.strip()
    resolved_summary = custom_prompt.strip()

    if source_type == "crawl_issue" and source_ref_id:
        with contextlib.suppress(ValueError):
            issue = await db.get(CrawlIssue, uuid.UUID(source_ref_id))
            if issue is not None:
                resolved_cat = resolved_cat or _infer_category_from_issue(issue.code)
                resolved_url = resolved_url or issue.url
                if not resolved_summary:
                    resolved_summary = (
                        f"Problema SEO Spider [{issue.severity.upper()} / {issue.code}] "
                        f"sulla pagina {issue.url}: {issue.message}"
                    )

    elif source_type == "watchdog_alert" and source_ref_id:
        with contextlib.suppress(ValueError):
            alert = await db.get(WatchdogAlert, uuid.UUID(source_ref_id))
            if alert is not None and alert.client_id == client_id:
                is_root = "robots" in alert.alert_type or "sitemap" in alert.alert_type
                resolved_cat = resolved_cat or ("root_files" if is_root else "onpage_meta")
                resolved_url = resolved_url or alert.domain
                if not resolved_summary:
                    resolved_summary = (
                        f"Alert Watchdog [{alert.alert_type}] su {alert.domain}: {alert.message}"
                    )

    elif source_type == "ai_visibility" and source_ref_id:
        with contextlib.suppress(ValueError):
            audit = await db.get(AiVisibilityAudit, uuid.UUID(source_ref_id))
            if audit is not None and audit.client_id == client_id:
                resolved_cat = resolved_cat or "root_files"
                resolved_url = resolved_url or audit.domain
                if not resolved_summary:
                    recs = "; ".join(audit.recommendations)
                    resolved_summary = (
                        f"Audit AI Visibility / GEO (score {audit.geo_score}/100) su "
                        f"{audit.domain}: llms_txt_found={audit.llms_txt_found}, "
                        f"llms_txt_valid={audit.llms_txt_valid}. Raccomandazioni: {recs}"
                    )

    elif source_type == "keyword_gap" and source_ref_id:
        with contextlib.suppress(ValueError):
            gap = await db.get(KeywordGapAnalysis, uuid.UUID(source_ref_id))
            if gap is not None and gap.client_id == client_id:
                resolved_cat = resolved_cat or "content_seo"
                if not resolved_summary:
                    top_kw = [r.get("keyword") for r in (gap.gap_matrix or [])[:5]]
                    resolved_summary = (
                        f"Opportunità Keyword Gap dal crawl {gap.crawl_id}: keyword "
                        f"mancanti/deboli {top_kw}"
                    )

    elif source_type in {"gsc_problem", "gsc_opportunity"} and source_ref_id:
        with contextlib.suppress(ValueError):
            report = await db.get(WeeklyReport, uuid.UUID(source_ref_id))
            if report is not None and report.client_id == client_id:
                resolved_cat = resolved_cat or (
                    "onpage_meta" if source_type == "gsc_problem" else "content_seo"
                )

    if not resolved_cat:
        resolved_cat = "onpage_meta"
    if not resolved_summary:
        resolved_summary = f"Ottimizzazione SEO ({resolved_cat}) per {resolved_url or 'il sito'}"

    return resolved_cat, resolved_url, resolved_summary


async def run_autofix_job(
    job_id: uuid.UUID,
    db_override: AsyncSession | None = None,
    github_transport: httpx.AsyncBaseTransport | None = None,
    llm_transport: httpx.AsyncBaseTransport | None = None,
) -> AutoFixJob | None:
    """Execute an AutoFixJob: read repo via GitHub API, generate AI patch, open PR."""

    async def _execute(db: AsyncSession) -> AutoFixJob | None:
        job = await db.get(AutoFixJob, job_id)
        if job is None:
            return None
        repo = await db.get(GitHubRepoConnection, job.repo_connection_id)
        if repo is None:
            job.status = "failed"
            job.error_message = "Connessione repository GitHub non trovata"
            await db.commit()
            return job

        job.status = "analyzing"
        job.error_message = None
        await db.commit()

        try:
            token = decrypt_value(repo.encrypted_token) if repo.encrypted_token else ""
            if not token:
                raise GitHubAPIError("Token GitHub non configurato su questa connessione")

            gh = GitHubClient(token, repo.repo_full_name, transport=github_transport)
            tree_paths = await gh.get_repo_tree(repo.default_branch)

            candidates = resolve_candidate_files(
                tree_paths=tree_paths,
                target_url=job.target_url,
                category=job.category,
                framework_hint=repo.framework_hint,
                content_root=repo.content_root,
                public_root=repo.public_root,
            )
            suggested_new = suggest_new_file_path(
                tree_paths=tree_paths,
                target_url=job.target_url,
                category=job.category,
                problem_summary=job.problem_summary,
                content_root=repo.content_root,
                public_root=repo.public_root,
            )

            existing_files: dict[str, str | None] = {}
            for path in candidates:
                existing_files[path] = await gh.get_file_content(path, repo.default_branch)
            if suggested_new and suggested_new not in existing_files:
                existing_files[suggested_new] = await gh.get_file_content(
                    suggested_new, repo.default_branch
                )

            patch = await generate_autofix_patch(
                db=db,
                category=job.category,
                problem_summary=job.problem_summary,
                target_url=job.target_url,
                existing_files=existing_files,
                repo_tree_sample=tree_paths,
                framework_hint=repo.framework_hint,
                suggested_new_path=suggested_new,
                llm_transport=llm_transport,
            )

            branch_name = f"seo-fix/{_slugify(patch['pr_title'])}-{str(job.id)[:8]}"
            commit_sha = await gh.create_branch_with_commit(
                base_branch=repo.default_branch,
                new_branch=branch_name,
                files=patch["files"],
                commit_message=patch["commit_message"],
            )
            pr_body = (
                "### SEO Dashboard — AI Auto-Fix\n\n"
                f"- **Categoria**: `{job.category}`\n"
                f"- **Rischio stimato**: `{patch['risk_level']}`\n"
                f"- **URL Target**: {job.target_url or 'N/A'}\n\n"
                f"**Spiegazione**:\n{patch['explanation']}\n"
            )
            pr_info = await gh.create_pull_request(
                title=patch["pr_title"],
                body=pr_body,
                head=branch_name,
                base=repo.default_branch,
            )

            ci_status = "unknown"
            with contextlib.suppress(GitHubAPIError):
                ci_status = await gh.get_ci_status(commit_sha)

            job.branch_name = branch_name
            job.commit_sha = commit_sha
            job.pr_number = int(pr_info["number"])
            job.pr_url = str(pr_info["html_url"])
            job.ci_status = ci_status
            job.unified_diff = patch["unified_diff"]
            job.ai_explanation = patch["explanation"]
            job.risk_level = patch["risk_level"]
            job.target_files = [f["path"] for f in patch["files"]]
            job.status = "pr_open"
            await db.commit()
            await db.refresh(job)

            if (
                repo.auto_merge_low_risk
                and job.risk_level == "low"
                and (not repo.require_ci_pass or job.ci_status == "success")
            ):
                await merge_autofix_job(
                    db, job, force=not repo.require_ci_pass, github_transport=github_transport
                )

            return job
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)[:2000]
            await db.commit()
            await db.refresh(job)
            return job

    if db_override is not None:
        return await _execute(db_override)

    async with async_session_factory() as db:
        return await _execute(db)


async def refresh_and_maybe_automerge_job(
    db: AsyncSession,
    job: AutoFixJob,
    github_transport: httpx.AsyncBaseTransport | None = None,
) -> AutoFixJob:
    """Refresh PR CI status from GitHub and auto-merge eligible low-risk PRs."""
    if job.status != "pr_open":
        return job
    repo = await db.get(GitHubRepoConnection, job.repo_connection_id)
    if repo is None:
        return job

    token = decrypt_value(repo.encrypted_token) if repo.encrypted_token else ""
    gh = GitHubClient(token, repo.repo_full_name, transport=github_transport)
    ref = job.commit_sha or job.branch_name
    ci = await gh.get_ci_status(ref)
    job.ci_status = ci
    await db.commit()
    await db.refresh(job)

    if (
        repo.auto_merge_low_risk
        and job.risk_level == "low"
        and (ci == "success" or not repo.require_ci_pass)
    ):
        return await merge_autofix_job(
            db, job, force=not repo.require_ci_pass, github_transport=github_transport
        )
    return job


async def merge_autofix_job(
    db: AsyncSession,
    job: AutoFixJob,
    force: bool = False,
    github_transport: httpx.AsyncBaseTransport | None = None,
) -> AutoFixJob:
    """Merge an open Auto-Fix PR into the repository's default branch (e.g. master)."""
    if job.status != "pr_open" or job.pr_number is None:
        raise ValueError("Solo le PR in stato 'pr_open' possono essere mergiate")
    repo = await db.get(GitHubRepoConnection, job.repo_connection_id)
    if repo is None:
        raise ValueError("Connessione repository non trovata")

    token = decrypt_value(repo.encrypted_token) if repo.encrypted_token else ""
    gh = GitHubClient(token, repo.repo_full_name, transport=github_transport)

    if repo.require_ci_pass and not force:
        ci = await gh.get_ci_status(job.commit_sha or job.branch_name)
        job.ci_status = ci
        if ci in {"pending", "failure"}:
            await db.commit()
            raise ValueError(f"Check CI GitHub in stato '{ci}': attendi CI verde o forza il merge.")

    merge_sha = await gh.merge_pull_request(
        pr_number=job.pr_number,
        merge_method=repo.merge_method,
        commit_title=f"fix(seo): merge PR #{job.pr_number} ({job.category})",
    )
    if merge_sha:
        job.commit_sha = merge_sha
    job.status = "merged"
    await db.commit()
    await db.refresh(job)
    return job


async def close_autofix_job(
    db: AsyncSession,
    job: AutoFixJob,
    github_transport: httpx.AsyncBaseTransport | None = None,
) -> AutoFixJob:
    """Close an open Auto-Fix PR and remove its temporary branch."""
    if job.status != "pr_open" or job.pr_number is None:
        raise ValueError("Solo le PR aperte possono essere chiuse")
    repo = await db.get(GitHubRepoConnection, job.repo_connection_id)
    if repo is None:
        raise ValueError("Connessione repository non trovata")

    token = decrypt_value(repo.encrypted_token) if repo.encrypted_token else ""
    gh = GitHubClient(token, repo.repo_full_name, transport=github_transport)
    await gh.close_pull_request(job.pr_number, branch_name=job.branch_name)
    job.status = "closed"
    await db.commit()
    await db.refresh(job)
    return job


async def revert_autofix_job(
    db: AsyncSession,
    job: AutoFixJob,
    github_transport: httpx.AsyncBaseTransport | None = None,
) -> AutoFixJob:
    """Create a rollback commit on default_branch reverting the merged Auto-Fix files."""
    if job.status != "merged" or not job.commit_sha:
        raise ValueError("Solo un fix già mergiato con commit SHA può essere revertito")
    repo = await db.get(GitHubRepoConnection, job.repo_connection_id)
    if repo is None:
        raise ValueError("Connessione repository non trovata")

    token = decrypt_value(repo.encrypted_token) if repo.encrypted_token else ""
    gh = GitHubClient(token, repo.repo_full_name, transport=github_transport)
    revert_sha = await gh.revert_files_on_branch(
        branch=repo.default_branch,
        target_files=list(job.target_files or []),
        fix_commit_sha=job.commit_sha,
        commit_message=f"revert(seo): rollback auto-fix PR #{job.pr_number or job.id}",
    )
    job.revert_commit_sha = revert_sha
    job.status = "reverted"
    await db.commit()
    await db.refresh(job)
    return job
