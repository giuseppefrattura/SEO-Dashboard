import base64
import json
import uuid

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value
from app.models.autofix import AutoFixJob, GitHubRepoConnection
from app.models.crawl import CrawlIssue, CrawlJob
from app.modules.autofix.generator import PatchValidationError, validate_patch_files
from app.modules.autofix.resolver import resolve_candidate_files, suggest_new_file_path
from app.modules.autofix.service import (
    close_autofix_job,
    merge_autofix_job,
    refresh_and_maybe_automerge_job,
    revert_autofix_job,
    run_autofix_job,
)


def test_resolver_and_patch_guardrails() -> None:
    tree = [
        ".github/workflows/deploy.yml",
        "content/blog/guida-seo.md",
        "layouts/_default/baseof.html",
        "static/robots.txt",
        "src/pages/contatti.astro",
        "_posts/2026-10-01-audit-tecnico.md",
    ]

    md_candidates = resolve_candidate_files(
        tree,
        "https://mysite.test/blog/guida-seo/",
        category="onpage_meta",
        framework_hint="hugo",
    )
    assert md_candidates[0] == "content/blog/guida-seo.md"

    jekyll_candidates = resolve_candidate_files(
        tree,
        "https://mysite.test/audit-tecnico/",
        category="onpage_meta",
        framework_hint="jekyll",
    )
    assert jekyll_candidates[0] == "_posts/2026-10-01-audit-tecnico.md"

    root_candidates = resolve_candidate_files(
        tree,
        "https://mysite.test/robots.txt",
        category="root_files",
    )
    assert root_candidates[0] == "static/robots.txt"

    suggested_llms = suggest_new_file_path(
        ["public/robots.txt", "src/pages/index.astro"],
        "https://mysite.test",
        category="root_files",
        problem_summary="Missing /llms.txt",
    )
    assert suggested_llms == "public/llms.txt"

    # Guardrail: reject workflow file edits
    with pytest.raises(PatchValidationError, match="Percorso protetto"):
        validate_patch_files(
            [{"path": ".github/workflows/deploy.yml", "content": "name: hack"}],
            {},
            category="root_files",
        )

    # Guardrail: reject invalid YAML frontmatter
    with pytest.raises(PatchValidationError, match="Frontmatter YAML"):
        validate_patch_files(
            [{"path": "content/blog/post.md", "content": "---\ntitle: ok\nno closing"}],
            {},
            category="onpage_meta",
        )

    # Guardrail: reject broken JSON-LD
    with pytest.raises(PatchValidationError, match="JSON-LD"):
        validate_patch_files(
            [
                {
                    "path": "index.html",
                    "content": '<script type="application/ld+json">{bad json</script>',
                }
            ],
            {},
            category="technical_code",
        )

    # Guardrail: reject excessive truncation on meta edits
    original = "a" * 500
    with pytest.raises(PatchValidationError, match="troncamento"):
        validate_patch_files(
            [{"path": "index.html", "content": "<title>Short</title>"}],
            {"index.html": original},
            category="onpage_meta",
        )


async def test_autofix_pr_merge_revert_and_rbac(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    c_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Static Site Co"},
    )
    assert c_resp.status_code == 201
    client_id = uuid.UUID(c_resp.json()["id"])

    # Configure OpenAI key for LLMClient.from_db
    await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={"values": {"default_llm_provider": "openai", "openai_api_key": "sk-test-key"}},
    )

    # Connect GitHub repository (master default)
    repo_resp = await client.post(
        "/api/v1/autofix/repos",
        headers=auth_headers,
        json={
            "client_id": str(client_id),
            "repo_full_name": "giuseppe/static-site",
            "default_branch": "master",
            "token": "github_pat_secret_12345",
            "framework_hint": "hugo",
            "auto_merge_low_risk": True,
            "require_ci_pass": True,
        },
    )
    assert repo_resp.status_code == 201
    repo_data = repo_resp.json()
    assert repo_data["has_token"] is True
    assert "encrypted_token" not in repo_data
    assert "token" not in repo_data
    repo_id = uuid.UUID(repo_data["id"])

    repo_row = await db_session.get(GitHubRepoConnection, repo_id)
    assert repo_row is not None
    assert decrypt_value(repo_row.encrypted_token) == "github_pat_secret_12345"

    # Seed a crawl issue
    crawl = CrawlJob(client_id=client_id, start_url="https://mysite.test/", status="completed")
    db_session.add(crawl)
    await db_session.flush()
    issue = CrawlIssue(
        crawl_id=crawl.id,
        url="https://mysite.test/blog/guida-seo/",
        code="MISSING_META_DESC",
        severity="warning",
        message="Meta description mancante",
    )
    db_session.add(issue)
    await db_session.commit()
    await db_session.refresh(issue)

    original_md = (
        "---\n"
        'title: "Guida SEO"\n'
        'description: ""\n'
        "---\n\n"
        "# Guida SEO Completa\n\nContenuto dell'articolo.\n"
    )
    fixed_md = (
        "---\n"
        'title: "Guida SEO"\n'
        'description: "Guida pratica SEO tecnica e on-page per siti statici in homelab."\n'
        "---\n\n"
        "# Guida SEO Completa\n\nContenuto dell'articolo.\n"
    )

    gh_state = {
        "ci": "pending",
        "merged": False,
        "closed": False,
        "reverted": False,
        "created_branch": "",
    }

    def github_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path == "/repos/giuseppe/static-site/git/ref/heads/master":
            sha = "merge_sha_999" if gh_state["merged"] else "master_sha_000"
            return httpx.Response(200, json={"object": {"sha": sha}})

        if request.method == "GET" and path.startswith("/repos/giuseppe/static-site/git/commits/"):
            sha = path.rsplit("/", 1)[-1]
            if sha == "merge_sha_999":
                return httpx.Response(
                    200,
                    json={"tree": {"sha": "tree_merge"}, "parents": [{"sha": "master_sha_000"}]},
                )
            return httpx.Response(
                200,
                json={"tree": {"sha": "tree_base"}, "parents": [{"sha": "prev_sha"}]},
            )

        if request.method == "GET" and path.startswith("/repos/giuseppe/static-site/git/trees/"):
            return httpx.Response(
                200,
                json={
                    "tree": [
                        {"path": "content/blog/guida-seo.md", "type": "blob"},
                        {"path": "public/robots.txt", "type": "blob"},
                    ]
                },
            )

        if request.method == "GET" and path.startswith("/repos/giuseppe/static-site/contents/"):
            file_path = path.split("/contents/", 1)[1]
            if file_path == "content/blog/guida-seo.md":
                b64 = base64.b64encode(original_md.encode("utf-8")).decode("ascii")
                return httpx.Response(200, json={"content": b64, "encoding": "base64"})
            return httpx.Response(404, json={"message": "Not Found"})

        if request.method == "POST" and path == "/repos/giuseppe/static-site/git/blobs":
            return httpx.Response(201, json={"sha": "blob_sha_1"})
        if request.method == "POST" and path == "/repos/giuseppe/static-site/git/trees":
            return httpx.Response(201, json={"sha": "tree_sha_1"})
        if request.method == "POST" and path == "/repos/giuseppe/static-site/git/commits":
            commit_sha = "revert_sha_777" if gh_state["merged"] else "fix_sha_111"
            if gh_state["merged"]:
                gh_state["reverted"] = True
            return httpx.Response(201, json={"sha": commit_sha})
        if request.method == "POST" and path == "/repos/giuseppe/static-site/git/refs":
            body = json.loads(request.content.decode("utf-8"))
            gh_state["created_branch"] = body["ref"]
            return httpx.Response(201, json=body)
        if (
            request.method == "PATCH"
            and path == "/repos/giuseppe/static-site/git/refs/heads/master"
        ):
            return httpx.Response(200, json={"object": {"sha": "revert_sha_777"}})

        if request.method == "POST" and path == "/repos/giuseppe/static-site/pulls":
            return httpx.Response(
                201,
                json={"number": 42, "html_url": "https://github.com/giuseppe/static-site/pull/42"},
            )
        if request.method == "GET" and path.endswith("/check-runs"):
            run = (
                {"status": "in_progress", "conclusion": None}
                if gh_state["ci"] == "pending"
                else {"status": "completed", "conclusion": "success"}
            )
            return httpx.Response(200, json={"check_runs": [run]})
        if request.method == "GET" and path.endswith("/status"):
            return httpx.Response(200, json={"state": gh_state["ci"], "statuses": []})
        if request.method == "PUT" and path == "/repos/giuseppe/static-site/pulls/42/merge":
            gh_state["merged"] = True
            return httpx.Response(200, json={"sha": "merge_sha_999", "merged": True})
        if request.method == "PATCH" and path == "/repos/giuseppe/static-site/pulls/43":
            gh_state["closed"] = True
            return httpx.Response(200, json={"state": "closed"})
        if request.method == "DELETE" and "/git/refs/heads/" in path:
            return httpx.Response(204)

        return httpx.Response(404, json={"message": f"Unhandled {request.method} {path}"})

    def llm_handler(request: httpx.Request) -> httpx.Response:
        patch_json = {
            "pr_title": "fix(seo): aggiungi meta description guida seo",
            "commit_message": "fix(seo): add meta description to content/blog/guida-seo.md",
            "explanation": "Compilata la meta description mancante nel frontmatter YAML.",
            "risk_level": "low",
            "files": [
                {
                    "path": "content/blog/guida-seo.md",
                    "action": "update",
                    "content": fixed_md,
                }
            ],
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(patch_json)}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 90},
            },
        )

    gh_transport = httpx.MockTransport(github_handler)
    llm_transport = httpx.MockTransport(llm_handler)

    # Create job referencing the crawl_issue
    job = AutoFixJob(
        client_id=client_id,
        repo_connection_id=repo_id,
        source_type="crawl_issue",
        source_ref_id=str(issue.id),
        category="onpage_meta",
        target_url=issue.url,
        problem_summary="Meta description mancante su /blog/guida-seo/",
        status="pending",
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)

    executed = await run_autofix_job(
        job.id,
        db_override=db_session,
        github_transport=gh_transport,
        llm_transport=llm_transport,
    )
    assert executed is not None
    assert executed.status == "pr_open"
    assert executed.pr_number == 42
    assert executed.ci_status == "pending"
    assert executed.risk_level == "low"
    assert executed.target_files == ["content/blog/guida-seo.md"]
    assert "a/content/blog/guida-seo.md" in executed.unified_diff
    assert '+description: "Guida pratica SEO' in executed.unified_diff

    # Merge blocked while CI is pending & require_ci_pass=True
    with pytest.raises(ValueError, match="CI"):
        await merge_autofix_job(db_session, executed, github_transport=gh_transport)

    # Once CI becomes success, polling triggers auto-merge for low-risk PR
    gh_state["ci"] = "success"
    merged_job = await refresh_and_maybe_automerge_job(
        db_session, executed, github_transport=gh_transport
    )
    assert merged_job.status == "merged"
    assert merged_job.commit_sha == "merge_sha_999"

    # Rollback (Revert) creates revert commit on master
    reverted = await revert_autofix_job(db_session, merged_job, github_transport=gh_transport)
    assert reverted.status == "reverted"
    assert reverted.revert_commit_sha == "revert_sha_777"
    assert gh_state["reverted"] is True

    # Close flow on another PR
    job2 = AutoFixJob(
        client_id=client_id,
        repo_connection_id=repo_id,
        source_type="manual",
        category="root_files",
        target_url="https://mysite.test/",
        status="pr_open",
        pr_number=43,
        branch_name="seo-fix/close-me",
    )
    db_session.add(job2)
    await db_session.commit()
    closed = await close_autofix_job(db_session, job2, github_transport=gh_transport)
    assert closed.status == "closed"
    assert gh_state["closed"] is True

    # Verify RBAC: viewer can read jobs (200) but cannot create repos or jobs (403)
    v_resp = await client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={"username": "fixviewer", "password": "viewer-pass-123", "role": "viewer"},
    )
    assert v_resp.status_code == 201
    v_id = v_resp.json()["id"]
    await client.put(
        f"/api/v1/users/{v_id}/clients",
        headers=auth_headers,
        json=[{"client_id": str(client_id), "role": "viewer"}],
    )
    v_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "fixviewer", "password": "viewer-pass-123"},
    )
    v_headers = {"Authorization": f"Bearer {v_login.json()['access_token']}"}

    assert (
        await client.get(f"/api/v1/autofix/jobs?client_id={client_id}", headers=v_headers)
    ).status_code == 200
    assert (
        await client.post(
            "/api/v1/autofix/jobs",
            headers=v_headers,
            json={"client_id": str(client_id), "problem_summary": "test"},
        )
    ).status_code == 403
