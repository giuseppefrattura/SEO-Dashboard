import json
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse, urlunparse

from selectolax.lexbor import LexborHTMLParser as HTMLParser


@dataclass
class ParsedPage:
    """Structured SEO and content data extracted from a single HTML document."""

    title: str | None = None
    title_length: int = 0
    meta_description: str | None = None
    meta_description_length: int = 0
    canonical_url: str | None = None
    meta_robots: str | None = None
    is_noindex: bool = False
    is_nofollow: bool = False
    headings: dict[str, list[str]] = field(default_factory=dict)
    h1_count: int = 0
    word_count: int = 0
    extracted_text: str = ""
    internal_links: list[str] = field(default_factory=list)
    external_links: list[str] = field(default_factory=list)
    images_count: int = 0
    images_missing_alt: int = 0
    json_ld_types: list[str] = field(default_factory=list)


def normalize_url(raw_url: str, base_url: str | None = None) -> str | None:
    """Resolve relative links, strip fragments, and normalize http(s) URLs."""
    cleaned = raw_url.strip()
    if not cleaned or cleaned.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    resolved = urljoin(base_url, cleaned) if base_url else cleaned
    parsed = urlparse(resolved)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    path = parsed.path or "/"
    # Normalize trailing slash only on root path or preserve non-root paths consistently.
    normalized = urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower(), path, "", parsed.query, "")
    )
    return normalized


def _extract_json_ld_types(node_data: object, found: list[str]) -> None:
    if isinstance(node_data, dict):
        raw_type = node_data.get("@type")
        if isinstance(raw_type, str) and raw_type not in found:
            found.append(raw_type)
        elif isinstance(raw_type, list):
            for item in raw_type:
                if isinstance(item, str) and item not in found:
                    found.append(item)
        graph = node_data.get("@graph")
        if isinstance(graph, list):
            for entry in graph:
                _extract_json_ld_types(entry, found)
    elif isinstance(node_data, list):
        for entry in node_data:
            _extract_json_ld_types(entry, found)


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_html(
    html: str,
    base_url: str,
    headers: dict[str, str] | None = None,
) -> ParsedPage:
    """Parse an HTML response and extract technical SEO signals and clean text."""
    tree = HTMLParser(html or "")
    parsed_base = urlparse(base_url)
    base_host = parsed_base.netloc.lower()

    title_node = tree.css_first("title")
    title = _clean_whitespace(title_node.text()) if title_node else None
    title = title or None

    meta_description: str | None = None
    meta_robots_tokens: list[str] = []
    for meta in tree.css("meta"):
        name = (meta.attributes.get("name") or "").strip().lower()
        content = _clean_whitespace(meta.attributes.get("content") or "")
        if not content:
            continue
        if name == "description" and meta_description is None:
            meta_description = content
        elif name in ("robots", "googlebot"):
            meta_robots_tokens.append(content.lower())

    if headers:
        x_robots = headers.get("x-robots-tag") or headers.get("X-Robots-Tag")
        if x_robots:
            meta_robots_tokens.append(x_robots.lower())

    meta_robots = ", ".join(meta_robots_tokens) if meta_robots_tokens else None
    is_noindex = bool(meta_robots and "noindex" in meta_robots)
    is_nofollow = bool(meta_robots and "nofollow" in meta_robots)

    canonical_url: str | None = None
    for link in tree.css("link"):
        rel = (link.attributes.get("rel") or "").lower().split()
        if "canonical" in rel:
            href = link.attributes.get("href")
            if href:
                canonical_url = normalize_url(href, base_url)
            break

    headings: dict[str, list[str]] = {}
    for level in range(1, 7):
        tag = f"h{level}"
        values = [_clean_whitespace(node.text()) for node in tree.css(tag)]
        values = [val for val in values if val]
        if values:
            headings[tag] = values

    internal_links: list[str] = []
    external_links: list[str] = []
    seen_internal: set[str] = set()
    seen_external: set[str] = set()
    for anchor in tree.css("a[href]"):
        href = anchor.attributes.get("href") or ""
        target = normalize_url(href, base_url)
        if not target:
            continue
        target_host = urlparse(target).netloc.lower()
        if target_host == base_host:
            if target not in seen_internal:
                seen_internal.add(target)
                internal_links.append(target)
        else:
            if target not in seen_external:
                seen_external.add(target)
                external_links.append(target)

    images = tree.css("img")
    images_count = len(images)
    images_missing_alt = sum(
        1 for img in images if not (img.attributes.get("alt") or "").strip()
    )

    json_ld_types: list[str] = []
    for script in tree.css('script[type="application/ld+json"]'):
        raw_json = script.text()
        if not raw_json or not raw_json.strip():
            continue
        try:
            data = json.loads(raw_json)
            _extract_json_ld_types(data, json_ld_types)
        except json.JSONDecodeError:
            continue

    # Strip non-visible tags before extracting main text.
    for tag_name in ("script", "style", "noscript", "svg"):
        for node in tree.css(tag_name):
            node.decompose()

    body = tree.body or tree.root
    raw_text = body.text(separator=" ") if body else ""
    extracted_text = _clean_whitespace(raw_text)
    words = [w for w in extracted_text.split(" ") if w]

    return ParsedPage(
        title=title,
        title_length=len(title) if title else 0,
        meta_description=meta_description,
        meta_description_length=len(meta_description) if meta_description else 0,
        canonical_url=canonical_url,
        meta_robots=meta_robots,
        is_noindex=is_noindex,
        is_nofollow=is_nofollow,
        headings=headings,
        h1_count=len(headings.get("h1", [])),
        word_count=len(words),
        extracted_text=extracted_text,
        internal_links=internal_links,
        external_links=external_links,
        images_count=images_count,
        images_missing_alt=images_missing_alt,
        json_ld_types=json_ld_types,
    )
