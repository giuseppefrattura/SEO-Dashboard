"""Map target URLs & SEO categories to source files inside static/Markdown GitHub repos."""

from __future__ import annotations

from urllib.parse import urlparse

TEXT_EXTENSIONS = (
    ".md",
    ".mdx",
    ".markdown",
    ".html",
    ".htm",
    ".astro",
    ".njk",
    ".hbs",
    ".liquid",
    ".txt",
    ".xml",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
)

IGNORED_PREFIXES = (
    ".git/",
    ".github/",
    "node_modules/",
    ".next/",
    "dist/",
    "build/",
    ".astro/",
)

LAYOUT_FILES = (
    "layouts/_default/baseof.html",
    "layouts/partials/head.html",
    "src/layouts/Layout.astro",
    "src/layouts/BaseLayout.astro",
    "_layouts/default.html",
    "_includes/head.html",
    "index.html",
)


def _is_editable_text(path: str) -> bool:
    low = path.lower()
    if any(low.startswith(prefix) or f"/{prefix}" in low for prefix in IGNORED_PREFIXES):
        return False
    if low.endswith(".env") or "/.env" in low:
        return False
    base = low.rsplit("/", 1)[-1]
    if base in {"_redirects", "cname"}:
        return True
    return low.endswith(TEXT_EXTENSIONS)


def _normalize_roots(
    content_root: str,
    public_root: str,
    framework_hint: str,
) -> tuple[list[str], list[str]]:
    c_roots = []
    if content_root.strip():
        c_roots.append(content_root.strip().strip("/") + "/")
    defaults_c = {
        "hugo": ["content/"],
        "astro": ["src/content/", "src/pages/"],
        "jekyll": ["_posts/", ""],
        "eleventy": ["src/", "posts/", ""],
        "html": [""],
        "auto": ["content/", "src/content/", "src/pages/", "_posts/", "posts/", "pages/", ""],
    }
    for root in defaults_c.get(framework_hint, defaults_c["auto"]):
        if root not in c_roots:
            c_roots.append(root)

    p_roots = []
    if public_root.strip():
        p_roots.append(public_root.strip().strip("/") + "/")
    for root in ["public/", "static/", ""]:
        if root not in p_roots:
            p_roots.append(root)
    return c_roots, p_roots


def resolve_candidate_files(
    tree_paths: list[str],
    target_url: str,
    category: str,
    framework_hint: str = "auto",
    content_root: str = "",
    public_root: str = "",
    limit: int = 6,
) -> list[str]:
    """Return ordered list of existing repo file paths most likely responsible for target_url."""
    editable = [p for p in tree_paths if _is_editable_text(p)]
    by_lower = {p.lower(): p for p in editable}
    c_roots, p_roots = _normalize_roots(content_root, public_root, framework_hint)

    matched: list[str] = []

    def _add(candidate: str) -> None:
        real = by_lower.get(candidate.lower().lstrip("/"))
        if real and real not in matched:
            matched.append(real)

    if category == "root_files":
        lower_url = (target_url or "").lower()
        root_names = ["robots.txt", "llms.txt", "sitemap.xml", "_redirects", "netlify.toml"]
        # Prioritize specifically mentioned root file if any
        for special in ["llms.txt", "robots.txt", "sitemap.xml", "_redirects"]:
            if special in lower_url:
                root_names.insert(0, special)
        for name in root_names:
            for p_root in p_roots:
                _add(f"{p_root}{name}")
            _add(name)
        return matched[:limit]

    parsed = urlparse(target_url) if target_url else urlparse("/")
    url_path = (parsed.path or "/").strip("/")

    if not url_path:
        # Homepage
        for root in c_roots:
            for idx_name in ("index.html", "index.md", "_index.md", "index.astro", "index.njk"):
                _add(f"{root}{idx_name}")
        for idx_name in ("index.html", "index.md", "_index.md", "src/pages/index.astro"):
            _add(idx_name)
    else:
        url_path_no_ext = url_path
        for ext in (".html", ".htm"):
            url_path_no_ext = url_path_no_ext.removesuffix(ext)
        slug = url_path_no_ext.rsplit("/", 1)[-1]

        exts = (".md", ".mdx", ".markdown", ".html", ".htm", ".astro", ".njk", ".liquid")
        for root in c_roots:
            for ext in exts:
                _add(f"{root}{url_path_no_ext}{ext}")
                _add(f"{root}{url_path_no_ext}/index{ext}")
                _add(f"{root}{url_path_no_ext}/_index{ext}")

        # Fuzzy slug match (handles Jekyll YYYY-MM-DD-slug.md or nested sections)
        for path in editable:
            low = path.lower()
            base = low.rsplit("/", 1)[-1]
            stem = base.rsplit(".", 1)[0]
            if (
                stem == slug or stem.endswith(f"-{slug}") or low.endswith(f"/{slug}/index.md")
            ) and path not in matched:
                matched.append(path)

    if category in {"technical_code", "onpage_meta"} and (
        category == "technical_code" or not matched
    ):
        for layout in LAYOUT_FILES:
            _add(layout)
        # Include Astro/Hugo/Jekyll layout files discovered in tree
        for path in editable:
            low = path.lower()
            if (
                "/layouts/" in f"/{low}" or "/_layouts/" in f"/{low}" or "/_includes/" in f"/{low}"
            ) and path not in matched:
                matched.append(path)

    return matched[:limit]


def suggest_new_file_path(
    tree_paths: list[str],
    target_url: str,
    category: str,
    problem_summary: str = "",
    content_root: str = "",
    public_root: str = "",
) -> str:
    """Suggest a safe default path when creating a new file (e.g. missing llms.txt or new post)."""
    lower_summary = f"{target_url} {problem_summary}".lower()
    editable_lower = {p.lower() for p in tree_paths}

    if category == "root_files" or "llms.txt" in lower_summary or "robots.txt" in lower_summary:
        filename = "llms.txt" if "llms.txt" in lower_summary else "robots.txt"
        if public_root.strip():
            return f"{public_root.strip().strip('/')}/{filename}"
        if any(p.startswith("public/") for p in editable_lower):
            return f"public/{filename}"
        if any(p.startswith("static/") for p in editable_lower):
            return f"static/{filename}"
        return filename

    parsed = urlparse(target_url) if target_url else urlparse("/nuova-scheda")
    slug = (parsed.path or "nuova-scheda").strip("/").replace("/", "-") or "index"
    slug = slug.removesuffix(".html")
    base_dir = content_root.strip().strip("/")
    if not base_dir:
        for candidate in ("src/content/blog", "content/blog", "content", "_posts", "src/pages"):
            if any(p.startswith(f"{candidate}/") for p in editable_lower):
                base_dir = candidate
                break
    return f"{base_dir}/{slug}.md" if base_dir else f"{slug}.md"
