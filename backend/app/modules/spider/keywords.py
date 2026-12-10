import csv
import io
import re
from collections import defaultdict

from sklearn.feature_extraction.text import TfidfVectorizer

STOPWORDS_IT_EN = sorted(
    {
        # Italian
        "a",
        "ad",
        "al",
        "allo",
        "alla",
        "ai",
        "agli",
        "alle",
        "anche",
        "avere",
        "che",
        "chi",
        "ci",
        "come",
        "con",
        "cosa",
        "cui",
        "da",
        "dal",
        "dallo",
        "dalla",
        "dai",
        "dagli",
        "dalle",
        "dei",
        "degli",
        "delle",
        "del",
        "della",
        "dello",
        "di",
        "dove",
        "e",
        "ed",
        "era",
        "essere",
        "fa",
        "fanno",
        "fare",
        "fra",
        "gli",
        "ha",
        "hanno",
        "ho",
        "i",
        "il",
        "in",
        "io",
        "la",
        "le",
        "lei",
        "li",
        "lo",
        "loro",
        "lui",
        "ma",
        "me",
        "mi",
        "mia",
        "mio",
        "molto",
        "ne",
        "negli",
        "nei",
        "nel",
        "nella",
        "nelle",
        "nello",
        "no",
        "noi",
        "non",
        "nostro",
        "o",
        "ogni",
        "per",
        "perche",
        "piu",
        "po",
        "poi",
        "puo",
        "quale",
        "quando",
        "quanto",
        "quello",
        "questa",
        "questo",
        "qui",
        "quindi",
        "se",
        "sei",
        "senza",
        "si",
        "sia",
        "siamo",
        "sono",
        "sopra",
        "sotto",
        "su",
        "sua",
        "suo",
        "sui",
        "sul",
        "sulla",
        "sulle",
        "sullo",
        "ti",
        "tra",
        "tu",
        "tua",
        "tuo",
        "tutti",
        "tutto",
        "un",
        "una",
        "uno",
        "va",
        "vai",
        "vi",
        "voi",
        "vostro",
        # English
        "about",
        "above",
        "after",
        "again",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "down",
        "during",
        "each",
        "few",
        "for",
        "from",
        "further",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "herself",
        "him",
        "himself",
        "his",
        "how",
        "if",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "more",
        "most",
        "my",
        "myself",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "out",
        "over",
        "own",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "you",
        "your",
        "yours",
    }
)


def _page_keyword_document(page: dict) -> str:
    """Combine title, H1s, and extracted body text with proportional heading weight."""
    text = page.get("extracted_text") or ""
    body_words = len(text.split()) if text else 0
    heading_weight = min(20, max(3, body_words // 15))

    parts: list[str] = []
    if page.get("title"):
        parts.extend([page["title"]] * heading_weight)
    headings = page.get("headings") or {}
    for h1 in headings.get("h1", []):
        parts.extend([h1] * heading_weight)
    for h2 in headings.get("h2", []):
        parts.extend([h2] * max(2, heading_weight // 2))
    if text:
        parts.append(text)
    return " ".join(parts)


def extract_page_keywords(
    pages: list[dict],
    top_n_per_page: int = 10,
    max_site_keywords: int = 100,
) -> tuple[dict[str, list[dict]], list[dict]]:
    """Extract TF-IDF n-gram keywords per page and aggregated site-level keywords."""
    indexable = [
        p for p in pages if p.get("status_code", 0) < 400 and not p.get("is_noindex", False)
    ]
    if not indexable:
        return {}, []

    docs = [_page_keyword_document(p) for p in indexable]
    if not any(doc.strip() for doc in docs):
        return {}, []

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 3),
        min_df=1,
        max_features=400,
        stop_words=STOPWORDS_IT_EN,
        token_pattern=r"(?u)\b[a-zA-ZÀ-ÿ0-9]{3,}\b",
    )
    try:
        matrix = vectorizer.fit_transform(docs)
    except ValueError:
        return {}, []

    terms = vectorizer.get_feature_names_out()
    per_page: dict[str, list[dict]] = {}
    site_scores: dict[str, float] = defaultdict(float)
    site_urls: dict[str, list[str]] = defaultdict(list)

    for idx, page in enumerate(indexable):
        row = matrix.getrow(idx)
        pairs = sorted(
            ((terms[col], float(val)) for col, val in zip(row.indices, row.data, strict=True)),
            key=lambda item: item[1],
            reverse=True,
        )
        top_items = [
            {"keyword": kw, "score": round(score, 4)} for kw, score in pairs[:top_n_per_page]
        ]
        per_page[page["url"]] = top_items

        for kw, score in pairs[: max(top_n_per_page, 15)]:
            site_scores[kw] += score
            if page["url"] not in site_urls[kw]:
                site_urls[kw].append(page["url"])

    site_keywords = [
        {
            "keyword": kw,
            "score": round(total_score, 4),
            "page_count": len(site_urls[kw]),
            "urls": site_urls[kw][:10],
        }
        for kw, total_score in sorted(site_scores.items(), key=lambda item: item[1], reverse=True)[
            :max_site_keywords
        ]
    ]
    return per_page, site_keywords


def parse_keyword_csv(csv_text: str) -> list[dict]:
    """Parse competitor or target keywords from CSV text."""
    if not csv_text or not csv_text.strip():
        return []

    sample = csv_text.strip()
    try:
        dialect = csv.Sniffer().sniff(sample[:1024], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(io.StringIO(sample), dialect=dialect)
    parsed: list[dict] = []
    if not reader.fieldnames:
        # Fallback: treat each non-empty line as a keyword.
        for line in sample.splitlines():
            kw = line.strip().lower()
            if kw and kw != "keyword":
                parsed.append({"keyword": kw, "source": "csv", "score": 1.0, "volume": 0})
        return parsed

    normalized_fields = {f.strip().lower(): f for f in reader.fieldnames if f}
    kw_col = (
        normalized_fields.get("keyword")
        or normalized_fields.get("query")
        or normalized_fields.get("term")
        or reader.fieldnames[0]
    )
    source_col = (
        normalized_fields.get("competitor")
        or normalized_fields.get("domain")
        or normalized_fields.get("source")
    )
    volume_col = (
        normalized_fields.get("volume")
        or normalized_fields.get("impressions")
        or normalized_fields.get("score")
    )

    for row in reader:
        raw_kw = (row.get(kw_col) or "").strip().lower()
        if not raw_kw:
            continue
        source = (row.get(source_col) or "csv").strip() if source_col else "csv"
        raw_vol = (row.get(volume_col) or "0").strip() if volume_col else "0"
        try:
            volume = float(re.sub(r"[^\d.]", "", raw_vol) or 0)
        except ValueError:
            volume = 0.0
        score = round(min(10.0, max(0.5, volume / 100.0 if volume > 10 else volume or 1.0)), 4)
        parsed.append(
            {
                "keyword": raw_kw,
                "source": source or "csv",
                "score": score,
                "volume": int(volume),
            }
        )
    return parsed


def _contains_phrase(text: str | None, phrase: str) -> bool:
    if not text or not phrase:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(phrase.lower())}(?!\w)", text.lower()))


def analyze_keyword_gap(
    target_pages: list[dict],
    competitor_pages_by_domain: dict[str, list[dict]],
    csv_keywords: list[dict] | None = None,
    gsc_queries: list[dict] | None = None,
) -> dict:
    """Compute keyword gap matrix, internal cannibalization, and thin-content opportunities."""
    per_page_kw, target_site_kw = extract_page_keywords(target_pages)
    target_score_map = {item["keyword"]: item for item in target_site_kw}

    # Merge optional GSC queries into target context.
    gsc_map: dict[str, dict] = {}
    for g in gsc_queries or []:
        q = (g.get("query") or "").strip().lower()
        if q:
            gsc_map[q] = {
                "impressions": int(g.get("impressions", 0)),
                "clicks": int(g.get("clicks", 0)),
                "position": float(g.get("position", 0.0)),
            }

    comp_scores_by_kw: dict[str, dict[str, float]] = defaultdict(dict)
    for domain, comp_pages in competitor_pages_by_domain.items():
        _, comp_site_kw = extract_page_keywords(comp_pages)
        for item in comp_site_kw:
            comp_scores_by_kw[item["keyword"]][domain] = item["score"]

    csv_volumes: dict[str, int] = defaultdict(int)
    for item in csv_keywords or []:
        kw = item["keyword"]
        src = item.get("source", "csv")
        prev = comp_scores_by_kw[kw].get(src, 0.0)
        comp_scores_by_kw[kw][src] = max(prev, float(item.get("score", 1.0)))
        csv_volumes[kw] = max(csv_volumes[kw], int(item.get("volume", 0)))

    all_keywords = set(target_score_map.keys()) | set(comp_scores_by_kw.keys())
    gap_matrix: list[dict] = []

    for kw in all_keywords:
        target_entry = target_score_map.get(kw)
        target_score = target_entry["score"] if target_entry else 0.0
        comp_map = comp_scores_by_kw.get(kw, {})
        comp_max = max(comp_map.values()) if comp_map else 0.0

        if target_score == 0.0 and comp_max > 0.0:
            gap_status = "missing"
        elif comp_max > 0.0 and target_score < comp_max * 0.7:
            gap_status = "weak"
        elif comp_max > 0.0:
            gap_status = "shared"
        else:
            gap_status = "strong"

        opportunity_score = round((comp_max * 1.5) - (target_score * 0.5), 4)
        if kw in gsc_map:
            opportunity_score += round(min(5.0, gsc_map[kw]["impressions"] / 200.0), 4)
        if csv_volumes.get(kw, 0) > 0:
            opportunity_score += round(min(5.0, csv_volumes[kw] / 500.0), 4)

        gap_matrix.append(
            {
                "keyword": kw,
                "gap_status": gap_status,
                "target_score": round(target_score, 4),
                "target_urls": target_entry["urls"] if target_entry else [],
                "competitors": comp_map,
                "competitor_max_score": round(comp_max, 4),
                "search_volume": csv_volumes.get(kw, 0),
                "gsc_impressions": gsc_map.get(kw, {}).get("impressions", 0),
                "opportunity_score": round(opportunity_score, 4),
            }
        )

    status_rank = {"missing": 0, "weak": 1, "shared": 2, "strong": 3}
    gap_matrix.sort(
        key=lambda row: (status_rank.get(row["gap_status"], 9), -row["opportunity_score"])
    )

    # Detect internal cannibalization: keyword is prominent in >= 2 indexable target pages.
    cannibal_urls: dict[str, list[str]] = defaultdict(list)
    for page in target_pages:
        if page.get("status_code", 0) >= 400 or page.get("is_noindex", False):
            continue
        url = page["url"]
        top_kws = {item["keyword"] for item in per_page_kw.get(url, [])[:8]}
        headings_h1 = " ".join((page.get("headings") or {}).get("h1", []))
        for kw in top_kws:
            if _contains_phrase(page.get("title"), kw) or _contains_phrase(headings_h1, kw):
                cannibal_urls[kw].append(url)

    cannibalization = [
        {"keyword": kw, "urls": sorted(urls), "count": len(urls)}
        for kw, urls in sorted(cannibal_urls.items(), key=lambda x: (-len(x[1]), x[0]))
        if len(urls) >= 2
    ]

    # Detect thin-content pages matching important keywords or high-impression queries.
    thin_opportunities: list[dict] = []
    for page in target_pages:
        if page.get("status_code", 0) >= 400 or page.get("is_noindex", False):
            continue
        wc = page.get("word_count", 0)
        if wc >= 300:
            continue
        url = page["url"]
        matched_kws = [item["keyword"] for item in per_page_kw.get(url, [])[:5]]
        impressions = 0
        for kw in matched_kws:
            impressions = max(impressions, gsc_map.get(kw, {}).get("impressions", 0))
            impressions = max(impressions, csv_volumes.get(kw, 0))
        if matched_kws:
            thin_opportunities.append(
                {
                    "url": url,
                    "title": page.get("title"),
                    "word_count": wc,
                    "keywords": matched_kws,
                    "signal_impressions": impressions,
                }
            )

    thin_opportunities.sort(key=lambda item: (-item["signal_impressions"], item["word_count"]))

    return {
        "target_keywords": target_site_kw,
        "gap_matrix": gap_matrix[:250],
        "cannibalization": cannibalization[:50],
        "thin_content_opportunities": thin_opportunities[:50],
    }
