"""LLM patch generator with syntax guardrails and unified diff builder."""

from __future__ import annotations

import difflib
import json
import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.llm.client import LLMClient

FORBIDDEN_PATH_PREFIXES = (".github/workflows/", ".github/", ".git/", "node_modules/")
MAX_FILES_PER_JOB = 5

JSON_LD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

SYSTEM_PROMPT = (
    "Sei un Senior Technical SEO Engineer esperto di siti statici e Markdown "
    "(HTML, Hugo, Astro, Jekyll, Eleventy). "
    "Ricevi un problema SEO rilevato da SEO Dashboard e il contenuto dei file rilevanti "
    "del repository GitHub. "
    "Rispondi ESCLUSIVAMENTE con un JSON valido (senza testo aggiuntivo) con questa struttura:\n"
    "{\n"
    '  "pr_title": "fix(seo): titolo breve della PR",\n'
    '  "commit_message": "fix(seo): messaggio commit",\n'
    '  "explanation": "Spiegazione sintetica in italiano della modifica applicata",\n'
    '  "risk_level": "low" | "medium" | "high",\n'
    '  "files": [\n'
    '    {"path": "percorso/relativo/file", "action": "update" | "create", '
    '"content": "CONTENUTO COMPLETO DEL FILE"}\n'
    "  ]\n"
    "}\n"
    "Regole inderogabili:\n"
    "- Non toccare mai .github/workflows/, file .env o file binari.\n"
    "- Per file esistenti restituisci sempre il contenuto COMPLETO aggiornato, preservando il "
    "frontmatter YAML/TOML esistente e tutto il corpo non correlato al fix.\n"
    "- I blocchi JSON-LD devono essere JSON validi.\n"
    "- Imposta risk_level='low' solo per meta description, title, alt immagini, robots.txt, "
    "llms.txt o link 404 puntuali; 'medium' per modifiche strutturali a singole pagine/contenuti; "
    "'high' per layout condivisi o file di configurazione."
)


class PatchValidationError(ValueError):
    """Raised when an AI-generated patch violates safety or syntax guardrails."""


def _validate_yaml_frontmatter(content: str, path: str) -> None:
    stripped = content.lstrip("\ufeff")
    if not stripped.startswith("---\n") and not stripped.startswith("---\r\n"):
        return
    parts = stripped.split("\n---", 1)
    if len(parts) < 2:
        raise PatchValidationError(f"Frontmatter YAML non chiuso in {path}")
    fm_body = parts[0].split("\n", 1)[1] if "\n" in parts[0] else ""
    for idx, line in enumerate(fm_body.splitlines(), start=1):
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("-") or line.startswith((" ", "\t")):
            continue
        if ":" not in line:
            raise PatchValidationError(
                f"Sintassi YAML frontmatter non valida in {path} riga {idx}: {s}"
            )


def _validate_json_ld(content: str, path: str) -> None:
    for idx, match in enumerate(JSON_LD_RE.findall(content), start=1):
        raw = match.strip()
        if not raw or "{{" in raw or "{%" in raw:
            # Skip template expressions (Astro/Hugo/Jekyll templating inside JSON-LD)
            continue
        try:
            json.loads(raw)
        except json.JSONDecodeError as exc:
            raise PatchValidationError(f"JSON-LD #{idx} non valido in {path}: {exc}") from exc


def validate_patch_files(
    proposed_files: list[dict],
    original_files: dict[str, str | None],
    category: str,
) -> None:
    """Enforce path safety, file limit, syntax, and anti-truncation guardrails."""
    if not proposed_files:
        raise PatchValidationError("La patch AI non contiene file da modificare.")
    if len(proposed_files) > MAX_FILES_PER_JOB:
        raise PatchValidationError(
            f"Troppi file modificati ({len(proposed_files)} > {MAX_FILES_PER_JOB})."
        )

    for entry in proposed_files:
        path = str(entry.get("path", "")).strip()
        content = entry.get("content")
        if not path or not isinstance(content, str):
            raise PatchValidationError("Ogni file della patch deve avere 'path' e 'content'.")
        if path.startswith("/") or ".." in path.split("/"):
            raise PatchValidationError(f"Percorso non sicuro rifiutato: {path}")
        low = path.lower()
        if any(low.startswith(prefix) or f"/{prefix}" in low for prefix in FORBIDDEN_PATH_PREFIXES):
            raise PatchValidationError(f"Percorso protetto non modificabile dall'AI: {path}")
        base = low.rsplit("/", 1)[-1]
        if base.startswith(".env"):
            raise PatchValidationError(f"File ambiente non modificabile: {path}")

        if low.endswith((".md", ".mdx", ".markdown")):
            _validate_yaml_frontmatter(content, path)
        if low.endswith((".html", ".htm", ".astro")):
            _validate_json_ld(content, path)

        prev = original_files.get(path)
        if (
            prev is not None
            and category == "onpage_meta"
            and len(prev) >= 300
            and len(content) < len(prev) * 0.4
        ):
            raise PatchValidationError(
                f"Possibile troncamento accidentale rilevato su {path} durante fix meta."
            )


def build_unified_diff(
    original_files: dict[str, str | None],
    proposed_files: list[dict[str, str]],
) -> str:
    """Compute concatenated git-style unified diff across all modified/created files."""
    chunks: list[str] = []
    for item in proposed_files:
        path = item["path"].lstrip("/")
        before = original_files.get(path)
        before_lines = (before or "").splitlines(keepends=True)
        after_lines = item["content"].splitlines(keepends=True)
        from_label = "/dev/null" if before is None else f"a/{path}"
        to_label = f"b/{path}"
        diff_lines = list(
            difflib.unified_diff(
                before_lines,
                after_lines,
                fromfile=from_label,
                tofile=to_label,
                n=3,
            )
        )
        if diff_lines:
            chunks.append("".join(diff_lines))
    return "\n".join(chunks)


def _extract_json_payload(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise PatchValidationError(f"Risposta LLM non in formato JSON: {exc}") from exc
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise PatchValidationError("Il JSON restituito dall'LLM deve essere un oggetto")
    return data


async def generate_autofix_patch(
    db: AsyncSession,
    category: str,
    problem_summary: str,
    target_url: str,
    existing_files: dict[str, str | None],
    repo_tree_sample: list[str],
    framework_hint: str = "auto",
    suggested_new_path: str = "",
    llm_transport=None,
) -> dict:
    """Call configured LLM to produce a validated multi-file patch and unified diff."""
    files_context = []
    for path, content in existing_files.items():
        if content is None:
            files_context.append(f"### FILE NON PRESENTE SU REPO: {path}")
        else:
            excerpt = content[:18000]
            files_context.append(f"### FILE: {path}\n```\n{excerpt}\n```")

    tree_excerpt = "\n".join(repo_tree_sample[:60])
    prompt = (
        f"Categoria fix: {category}\n"
        f"Framework rilevato/hint: {framework_hint}\n"
        f"URL target: {target_url or '(root / globale)'}\n"
        f"Percorso suggerito se serve nuovo file: {suggested_new_path or '(scegli dal tree)'}\n\n"
        f"PROBLEMA RILEVATO DA RISOLVERE:\n{problem_summary}\n\n"
        f"STRUTTURA FILE REPOSITORY (estratto):\n{tree_excerpt}\n\n"
        "CONTENUTO FILE CANDIDATI:\n" + "\n\n".join(files_context)
    )

    llm = await LLMClient.from_db(db, transport=llm_transport)
    response = await llm.generate(prompt=prompt, system_prompt=SYSTEM_PROMPT)
    parsed = _extract_json_payload(response.text)

    raw_files = parsed.get("files") or []
    normalized_files: list[dict[str, str]] = []
    for f in raw_files:
        if isinstance(f, dict) and f.get("path") and isinstance(f.get("content"), str):
            normalized_files.append(
                {
                    "path": str(f["path"]).strip().lstrip("/"),
                    "action": str(f.get("action") or "update"),
                    "content": f["content"],
                }
            )

    validate_patch_files(normalized_files, existing_files, category)
    diff_text = build_unified_diff(existing_files, normalized_files)

    risk = str(parsed.get("risk_level") or "medium").lower()
    if risk not in {"low", "medium", "high"}:
        risk = "medium"

    return {
        "pr_title": str(parsed.get("pr_title") or "fix(seo): AI Auto-Fix").strip()[:240],
        "commit_message": str(parsed.get("commit_message") or "fix(seo): AI Auto-Fix").strip(),
        "explanation": str(parsed.get("explanation") or "").strip(),
        "risk_level": risk,
        "files": normalized_files,
        "unified_diff": diff_text,
    }
