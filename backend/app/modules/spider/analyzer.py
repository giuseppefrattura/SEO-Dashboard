from collections import Counter, defaultdict
from dataclasses import dataclass, field

from app.modules.spider.duplicates import DuplicateClusterResult


@dataclass
class IssueRecord:
    url: str
    code: str
    severity: str  # "critical" | "warning" | "info"
    message: str
    details: dict = field(default_factory=dict)


def analyze_pages_and_issues(
    pages: list[dict],
    start_url: str,
    duplicate_clusters: list[DuplicateClusterResult],
    cannibalization: list[dict] | None = None,
) -> list[IssueRecord]:
    """Compute link graph metrics (inlinks, orphans, broken links) and technical SEO issues."""
    by_url = {p["url"]: p for p in pages}
    status_by_url = {p["url"]: p.get("status_code", 0) for p in pages}

    inlinks: Counter[str] = Counter()
    for page in pages:
        for target in page.get("outbound_links", []):
            if target in by_url and target != page["url"]:
                inlinks[target] += 1

    # Mutate in-memory page dicts with computed link metrics.
    for page in pages:
        url = page["url"]
        outbound = page.get("outbound_links", [])
        broken = sum(1 for target in outbound if status_by_url.get(target, 200) >= 400)
        page["inlinks_count"] = inlinks[url]
        page["broken_links_count"] = broken
        page["is_orphan"] = (
            url != start_url and inlinks[url] == 0 and page.get("status_code", 0) < 400
        )

    issues: list[IssueRecord] = []

    # Duplicate title / meta description grouping among indexable 2xx pages.
    titles: dict[str, list[str]] = defaultdict(list)
    descriptions: dict[str, list[str]] = defaultdict(list)

    for page in pages:
        url = page["url"]
        status = page.get("status_code", 0)
        redirect_chain = page.get("redirect_chain") or []

        if status == 0 or status >= 500:
            issues.append(
                IssueRecord(
                    url=url,
                    code="HTTP_5XX",
                    severity="critical",
                    message=f"Errore server o connessione fallita (HTTP {status})",
                    details={"status_code": status},
                )
            )
            continue

        if 400 <= status < 500:
            issues.append(
                IssueRecord(
                    url=url,
                    code="HTTP_4XX",
                    severity="critical",
                    message=f"Pagina non trovata o errore client (HTTP {status})",
                    details={"status_code": status},
                )
            )
            continue

        if len(redirect_chain) >= 2:
            issues.append(
                IssueRecord(
                    url=url,
                    code="REDIRECT_CHAIN",
                    severity="critical",
                    message=f"Catena di redirect con {len(redirect_chain)} hop",
                    details={"hops": len(redirect_chain), "chain": redirect_chain},
                )
            )
        elif len(redirect_chain) == 1:
            issues.append(
                IssueRecord(
                    url=url,
                    code="REDIRECT_3XX",
                    severity="info",
                    message=f"URL reindirizzato ({redirect_chain[0].get('status_code')})",
                    details={"chain": redirect_chain},
                )
            )

        if page.get("broken_links_count", 0) > 0:
            issues.append(
                IssueRecord(
                    url=url,
                    code="BROKEN_INTERNAL_LINK",
                    severity="critical",
                    message=f"Contiene {page['broken_links_count']} link interni rotti (4xx/5xx)",
                    details={"broken_links_count": page["broken_links_count"]},
                )
            )

        if page.get("is_noindex"):
            issues.append(
                IssueRecord(
                    url=url,
                    code="NOINDEX_PAGE",
                    severity="info",
                    message="Pagina marcata con direttiva noindex",
                    details={"meta_robots": page.get("meta_robots")},
                )
            )

        title = page.get("title")
        title_len = page.get("title_length", 0)
        if not title:
            issues.append(
                IssueRecord(
                    url=url,
                    code="MISSING_TITLE",
                    severity="critical",
                    message="Tag <title> mancante o vuoto",
                )
            )
        else:
            if not page.get("is_noindex"):
                titles[title.strip().lower()].append(url)
            if title_len < 30:
                issues.append(
                    IssueRecord(
                        url=url,
                        code="TITLE_TOO_SHORT",
                        severity="info",
                        message=f"Title troppo corto ({title_len} caratteri, consigliati 30–60)",
                        details={"length": title_len},
                    )
                )
            elif title_len > 60:
                issues.append(
                    IssueRecord(
                        url=url,
                        code="TITLE_TOO_LONG",
                        severity="info",
                        message=f"Title troppo lungo ({title_len} caratteri, consigliati <= 60)",
                        details={"length": title_len},
                    )
                )

        desc = page.get("meta_description")
        desc_len = page.get("meta_description_length", 0)
        if not desc:
            issues.append(
                IssueRecord(
                    url=url,
                    code="MISSING_META_DESC",
                    severity="warning",
                    message="Meta description mancante",
                )
            )
        else:
            if not page.get("is_noindex"):
                descriptions[desc.strip().lower()].append(url)
            if desc_len > 160:
                issues.append(
                    IssueRecord(
                        url=url,
                        code="META_DESC_TOO_LONG",
                        severity="info",
                        message=(
                            f"Meta description lunga ({desc_len} caratteri, consigliati <= 160)"
                        ),
                        details={"length": desc_len},
                    )
                )

        h1_count = page.get("h1_count", 0)
        if h1_count == 0:
            issues.append(
                IssueRecord(
                    url=url,
                    code="MISSING_H1",
                    severity="warning",
                    message="Intestazione H1 mancante",
                )
            )
        elif h1_count > 1:
            issues.append(
                IssueRecord(
                    url=url,
                    code="MULTIPLE_H1",
                    severity="warning",
                    message=f"Trovati {h1_count} tag H1 nella stessa pagina",
                    details={"h1_count": h1_count},
                )
            )

        if not page.get("canonical_url"):
            issues.append(
                IssueRecord(
                    url=url,
                    code="MISSING_CANONICAL",
                    severity="info",
                    message="Tag <link rel=\"canonical\"> assente",
                )
            )

        if page.get("word_count", 0) < 300 and not page.get("is_noindex"):
            issues.append(
                IssueRecord(
                    url=url,
                    code="THIN_CONTENT",
                    severity="warning",
                    message=f"Contenuto scarso ({page.get('word_count', 0)} parole, soglia 300)",
                    details={"word_count": page.get("word_count", 0)},
                )
            )

        if page.get("is_orphan"):
            issues.append(
                IssueRecord(
                    url=url,
                    code="ORPHAN_PAGE",
                    severity="warning",
                    message="Pagina orfana (nessun link interno in ingresso rilevato)",
                )
            )

        missing_alt = page.get("images_missing_alt", 0)
        if missing_alt > 0:
            issues.append(
                IssueRecord(
                    url=url,
                    code="IMAGES_MISSING_ALT",
                    severity="info",
                    message=f"{missing_alt} immagini senza attributo alt",
                    details={"images_missing_alt": missing_alt},
                )
            )

        if page.get("ttfb_ms", 0.0) > 1500.0:
            issues.append(
                IssueRecord(
                    url=url,
                    code="SLOW_TTFB",
                    severity="warning",
                    message=f"TTFB elevato ({page['ttfb_ms']:.0f} ms > 1500 ms)",
                    details={"ttfb_ms": page["ttfb_ms"]},
                )
            )

    for _, dup_urls in titles.items():
        if len(dup_urls) >= 2:
            for url in dup_urls:
                issues.append(
                    IssueRecord(
                        url=url,
                        code="DUPLICATE_TITLE",
                        severity="warning",
                        message=f"Title duplicato condiviso con altre {len(dup_urls) - 1} pagine",
                        details={"urls": dup_urls},
                    )
                )

    for _, dup_urls in descriptions.items():
        if len(dup_urls) >= 2:
            for url in dup_urls:
                issues.append(
                    IssueRecord(
                        url=url,
                        code="DUPLICATE_META_DESC",
                        severity="warning",
                        message=(
                            f"Meta description duplicata con altre {len(dup_urls) - 1} pagine"
                        ),
                        details={"urls": dup_urls},
                    )
                )

    for cluster in duplicate_clusters:
        code = "EXACT_DUPLICATE" if cluster.cluster_type == "exact" else "NEAR_DUPLICATE"
        severity = "critical" if cluster.cluster_type == "exact" else "warning"
        label = (
            "Contenuto duplicato esatto"
            if cluster.cluster_type == "exact"
            else "Contenuto quasi-duplicato"
        )
        for url in cluster.urls:
            if url == cluster.canonical_candidate_url:
                continue
            issues.append(
                IssueRecord(
                    url=url,
                    code=code,
                    severity=severity,
                    message=(
                        f"{label} ({int(cluster.similarity * 100)}% simile a "
                        f"{cluster.canonical_candidate_url})"
                    ),
                    details={
                        "similarity": cluster.similarity,
                        "canonical_candidate": cluster.canonical_candidate_url,
                    },
                )
            )

    for entry in cannibalization or []:
        kw = entry["keyword"]
        urls = entry["urls"]
        for url in urls:
            issues.append(
                IssueRecord(
                    url=url,
                    code="KEYWORD_CANNIBALIZATION",
                    severity="info",
                    message=(
                        f"Possibile cannibalizzazione sulla keyword '{kw}' ({len(urls)} pagine)"
                    ),
                    details={"keyword": kw, "urls": urls},
                )
            )

    return issues
