"""Async GitHub REST & Git Data API client for PR-based SEO Auto-Fix."""

from __future__ import annotations

import base64
import contextlib
from urllib.parse import quote

import httpx


class GitHubAPIError(RuntimeError):
    """Raised when GitHub REST API returns an error or invalid payload."""


class GitHubClient:
    """Thin async GitHub REST/Git Data API client using Fine-Grained PAT."""

    BASE_URL = "https://api.github.com"

    def __init__(
        self,
        token: str,
        repo_full_name: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        cleaned_repo = repo_full_name.strip().strip("/")
        if "/" not in cleaned_repo:
            raise GitHubAPIError("repo_full_name must be in 'owner/repo' format")
        self.token = token.strip()
        self.repo_full_name = cleaned_repo
        self.transport = transport

    def _client(self) -> httpx.AsyncClient:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "SEODashboard-AutoFix/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        kwargs: dict = {
            "base_url": self.BASE_URL,
            "headers": headers,
            "timeout": httpx.Timeout(30.0),
        }
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.AsyncClient(**kwargs)

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        async with self._client() as client:
            resp = await client.request(method, path, **kwargs)
        if resp.status_code >= 400:
            detail = resp.text[:400]
            with contextlib.suppress(Exception):
                body = resp.json()
                detail = body.get("message") or detail
            raise GitHubAPIError(f"GitHub API {resp.status_code} on {path}: {detail}")
        return resp

    async def verify_access(self) -> dict:
        """Verify repository exists and token has access."""
        resp = await self._request("GET", f"/repos/{self.repo_full_name}")
        data = resp.json()
        return {
            "full_name": data.get("full_name", self.repo_full_name),
            "default_branch": data.get("default_branch", "master"),
            "private": bool(data.get("private", False)),
            "permissions": data.get("permissions", {}),
        }

    async def get_branch_sha(self, branch: str) -> str:
        """Return current HEAD commit SHA of a branch."""
        encoded = quote(branch, safe="/")
        resp = await self._request("GET", f"/repos/{self.repo_full_name}/git/ref/heads/{encoded}")
        return str(resp.json()["object"]["sha"])

    async def get_commit_tree_and_parents(self, commit_sha: str) -> tuple[str, list[str]]:
        """Return (tree_sha, parent_shas) for a commit."""
        resp = await self._request("GET", f"/repos/{self.repo_full_name}/git/commits/{commit_sha}")
        data = resp.json()
        tree_sha = str(data["tree"]["sha"])
        parents = [str(p["sha"]) for p in data.get("parents", [])]
        return tree_sha, parents

    async def get_repo_tree(self, branch_or_sha: str) -> list[str]:
        """Return list of all blob file paths in repository at ref."""
        encoded = quote(branch_or_sha, safe="")
        resp = await self._request(
            "GET",
            f"/repos/{self.repo_full_name}/git/trees/{encoded}",
            params={"recursive": "1"},
        )
        tree = resp.json().get("tree", [])
        return [str(item["path"]) for item in tree if item.get("type") == "blob"]

    async def get_file_content(self, path: str, ref: str) -> str | None:
        """Fetch UTF-8 file text at ref, returning None if file does not exist."""
        clean_path = path.lstrip("/")
        encoded_path = quote(clean_path, safe="/")
        async with self._client() as client:
            resp = await client.get(
                f"/repos/{self.repo_full_name}/contents/{encoded_path}",
                params={"ref": ref},
            )
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise GitHubAPIError(f"GitHub API {resp.status_code} reading {clean_path}")
        data = resp.json()
        if isinstance(data, list):
            return None
        raw_content = str(data.get("content", ""))
        encoding = data.get("encoding", "base64")
        if encoding == "base64":
            return base64.b64decode(raw_content).decode("utf-8", errors="replace")
        return raw_content

    async def create_branch_with_commit(
        self,
        base_branch: str,
        new_branch: str,
        files: list[dict[str, str]],
        commit_message: str,
    ) -> str:
        """Create a new branch from base_branch with an atomic multi-file commit."""
        base_sha = await self.get_branch_sha(base_branch)
        base_tree_sha, _ = await self.get_commit_tree_and_parents(base_sha)

        tree_entries: list[dict[str, object]] = []
        for item in files:
            blob_resp = await self._request(
                "POST",
                f"/repos/{self.repo_full_name}/git/blobs",
                json={"content": item["content"], "encoding": "utf-8"},
            )
            blob_sha = str(blob_resp.json()["sha"])
            tree_entries.append(
                {
                    "path": item["path"].lstrip("/"),
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob_sha,
                }
            )

        tree_resp = await self._request(
            "POST",
            f"/repos/{self.repo_full_name}/git/trees",
            json={"base_tree": base_tree_sha, "tree": tree_entries},
        )
        new_tree_sha = str(tree_resp.json()["sha"])

        commit_resp = await self._request(
            "POST",
            f"/repos/{self.repo_full_name}/git/commits",
            json={"message": commit_message, "tree": new_tree_sha, "parents": [base_sha]},
        )
        new_commit_sha = str(commit_resp.json()["sha"])

        await self._request(
            "POST",
            f"/repos/{self.repo_full_name}/git/refs",
            json={"ref": f"refs/heads/{new_branch}", "sha": new_commit_sha},
        )
        return new_commit_sha

    async def create_pull_request(
        self,
        title: str,
        body: str,
        head: str,
        base: str,
    ) -> dict[str, object]:
        """Open a Pull Request and return PR metadata."""
        resp = await self._request(
            "POST",
            f"/repos/{self.repo_full_name}/pulls",
            json={"title": title[:240], "body": body, "head": head, "base": base},
        )
        data = resp.json()
        return {"number": int(data["number"]), "html_url": str(data["html_url"])}

    async def get_ci_status(self, ref: str) -> str:
        """Return aggregated CI status ('success' | 'failure' | 'pending' | 'unknown')."""
        runs_resp = await self._request(
            "GET", f"/repos/{self.repo_full_name}/commits/{ref}/check-runs"
        )
        status_resp = await self._request(
            "GET", f"/repos/{self.repo_full_name}/commits/{ref}/status"
        )
        check_runs = runs_resp.json().get("check_runs", [])
        combined = status_resp.json()
        combined_state = str(combined.get("state", "pending"))
        statuses_count = len(combined.get("statuses", []))

        if not check_runs and statuses_count == 0:
            return "unknown"

        for run in check_runs:
            if run.get("status") != "completed":
                return "pending"
            if run.get("conclusion") in {"failure", "cancelled", "timed_out", "action_required"}:
                return "failure"

        if statuses_count > 0:
            if combined_state in {"failure", "error"}:
                return "failure"
            if combined_state == "pending":
                return "pending"

        return "success"

    async def merge_pull_request(
        self,
        pr_number: int,
        merge_method: str = "squash",
        commit_title: str = "",
    ) -> str:
        """Merge an open Pull Request and return resulting merge commit SHA."""
        payload: dict[str, object] = {"merge_method": merge_method}
        if commit_title:
            payload["commit_title"] = commit_title[:240]
        resp = await self._request(
            "PUT",
            f"/repos/{self.repo_full_name}/pulls/{pr_number}/merge",
            json=payload,
        )
        return str(resp.json().get("sha", ""))

    async def close_pull_request(self, pr_number: int, branch_name: str = "") -> None:
        """Close an open Pull Request and delete its feature branch best-effort."""
        await self._request(
            "PATCH",
            f"/repos/{self.repo_full_name}/pulls/{pr_number}",
            json={"state": "closed"},
        )
        if branch_name:
            encoded = quote(branch_name, safe="/")
            with contextlib.suppress(GitHubAPIError):
                await self._request(
                    "DELETE", f"/repos/{self.repo_full_name}/git/refs/heads/{encoded}"
                )

    async def revert_files_on_branch(
        self,
        branch: str,
        target_files: list[str],
        fix_commit_sha: str,
        commit_message: str,
    ) -> str:
        """Create a revert commit on branch restoring target_files to pre-fix state."""
        head_sha = await self.get_branch_sha(branch)
        head_tree_sha, _ = await self.get_commit_tree_and_parents(head_sha)
        _, fix_parents = await self.get_commit_tree_and_parents(fix_commit_sha)
        if not fix_parents:
            raise GitHubAPIError("Cannot determine parent commit for revert")
        parent_sha = fix_parents[0]

        tree_entries: list[dict[str, object]] = []
        for path in target_files:
            clean_path = path.lstrip("/")
            prev_content = await self.get_file_content(clean_path, parent_sha)
            if prev_content is None:
                # File was newly created by the fix -> remove it via sha=None
                tree_entries.append(
                    {
                        "path": clean_path,
                        "mode": "100644",
                        "type": "blob",
                        "sha": None,
                    }
                )
            else:
                blob_resp = await self._request(
                    "POST",
                    f"/repos/{self.repo_full_name}/git/blobs",
                    json={"content": prev_content, "encoding": "utf-8"},
                )
                tree_entries.append(
                    {
                        "path": clean_path,
                        "mode": "100644",
                        "type": "blob",
                        "sha": str(blob_resp.json()["sha"]),
                    }
                )

        if not tree_entries:
            raise GitHubAPIError("No target files recorded to revert")

        tree_resp = await self._request(
            "POST",
            f"/repos/{self.repo_full_name}/git/trees",
            json={"base_tree": head_tree_sha, "tree": tree_entries},
        )
        new_tree_sha = str(tree_resp.json()["sha"])

        commit_resp = await self._request(
            "POST",
            f"/repos/{self.repo_full_name}/git/commits",
            json={"message": commit_message, "tree": new_tree_sha, "parents": [head_sha]},
        )
        revert_sha = str(commit_resp.json()["sha"])

        encoded_branch = quote(branch, safe="/")
        await self._request(
            "PATCH",
            f"/repos/{self.repo_full_name}/git/refs/heads/{encoded_branch}",
            json={"sha": revert_sha},
        )
        return revert_sha
