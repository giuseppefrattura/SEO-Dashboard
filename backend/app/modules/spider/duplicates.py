import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class DuplicateClusterResult:
    cluster_type: str  # "exact" | "near"
    similarity: float
    canonical_candidate_url: str
    urls: list[str]


def normalize_text(text: str) -> str:
    """Lowercase and strip punctuation/extra spaces for stable content hashing."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s]", " ", lowered, flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def compute_content_hash(text: str) -> str:
    """Compute SHA-256 hex digest of normalized page text."""
    normalized = normalize_text(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _shingles(text: str, k: int = 3) -> set[str]:
    tokens = normalize_text(text).split(" ")
    tokens = [t for t in tokens if t]
    if not tokens:
        return set()
    if len(tokens) < k:
        return {" ".join(tokens)}
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def compute_simhash(text: str) -> str:
    """Compute a 64-bit SimHash signature over word 3-shingles as a 16-char hex string."""
    features = _shingles(text, k=3)
    if not features:
        return "0" * 16

    weights = [0] * 64
    for feature in features:
        digest = int.from_bytes(hashlib.md5(feature.encode("utf-8")).digest()[:8], "big")
        for bit in range(64):
            if digest & (1 << bit):
                weights[bit] += 1
            else:
                weights[bit] -= 1

    fingerprint = 0
    for bit, weight in enumerate(weights):
        if weight > 0:
            fingerprint |= 1 << bit
    return f"{fingerprint:016x}"


def simhash_similarity(hex_a: str, hex_b: str) -> float:
    """Return normalized Hamming similarity in [0.0, 1.0] between two 64-bit SimHashes."""
    xor_val = int(hex_a, 16) ^ int(hex_b, 16)
    diff_bits = xor_val.bit_count()
    return 1.0 - (diff_bits / 64.0)


def _jaccard_similarity(set_a: set[str], set_b: set[str]) -> float:
    if not set_a or not set_b:
        return 0.0
    union_len = len(set_a | set_b)
    return len(set_a & set_b) / union_len if union_len else 0.0


def _pick_canonical(urls: list[str], page_meta: dict[str, dict]) -> str:
    """Select the strongest canonical candidate (shortest URL, lowest depth, highest inlinks)."""
    return min(
        urls,
        key=lambda u: (
            page_meta[u].get("depth", 999),
            -page_meta[u].get("inlinks_count", 0),
            len(u),
            u,
        ),
    )


def detect_duplicate_clusters(
    pages: list[dict],
    similarity_threshold: float = 0.85,
    min_words: int = 30,
) -> list[DuplicateClusterResult]:
    """Detect exact (SHA-256) and near-duplicate (SimHash + shingle Jaccard) page clusters."""
    eligible = [
        p
        for p in pages
        if p.get("status_code", 0) < 400
        and p.get("word_count", 0) >= min_words
        and p.get("content_hash")
    ]
    if len(eligible) < 2:
        return []

    page_meta = {p["url"]: p for p in eligible}
    clusters: list[DuplicateClusterResult] = []

    # 1. Exact duplicate clusters by SHA-256 hash.
    by_hash: dict[str, list[str]] = defaultdict(list)
    for page in eligible:
        by_hash[page["content_hash"]].append(page["url"])

    exact_groups: dict[str, set[str]] = {}
    for content_hash, urls in by_hash.items():
        if len(urls) >= 2:
            sorted_urls = sorted(urls)
            canonical = _pick_canonical(sorted_urls, page_meta)
            clusters.append(
                DuplicateClusterResult(
                    cluster_type="exact",
                    similarity=1.0,
                    canonical_candidate_url=canonical,
                    urls=sorted_urls,
                )
            )
            group_set = set(sorted_urls)
            for u in sorted_urls:
                exact_groups[u] = group_set
            _ = content_hash

    # 2. Near-duplicate clusters via SimHash + shingle Jaccard verification.
    shingles_by_url = {p["url"]: _shingles(p.get("extracted_text", ""), k=3) for p in eligible}
    simhashes = {p["url"]: p.get("simhash") or "0" * 16 for p in eligible}
    urls_list = [p["url"] for p in eligible]

    parent = {u: u for u in urls_list}
    pair_scores: list[tuple[str, str, float]] = []

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # Pre-filter with relaxed SimHash threshold, then verify with exact shingle Jaccard / blend.
    simhash_prefilter = max(0.65, similarity_threshold - 0.15)
    for i in range(len(urls_list)):
        u1 = urls_list[i]
        for j in range(i + 1, len(urls_list)):
            u2 = urls_list[j]
            if page_meta[u1]["content_hash"] == page_meta[u2]["content_hash"]:
                continue
            sh_sim = simhash_similarity(simhashes[u1], simhashes[u2])
            if sh_sim < simhash_prefilter:
                continue
            jaccard = _jaccard_similarity(shingles_by_url[u1], shingles_by_url[u2])
            blended = max(jaccard, (sh_sim + jaccard) / 2.0)
            if blended >= similarity_threshold or jaccard >= similarity_threshold:
                union(u1, u2)
                pair_scores.append((u1, u2, round(blended, 4)))

    near_components: dict[str, list[str]] = defaultdict(list)
    for u in urls_list:
        near_components[find(u)].append(u)

    for members in near_components.values():
        if len(members) < 2:
            continue
        # Skip if all members actually belong to a single exact group.
        if all(m in exact_groups and exact_groups[m].issuperset(members) for m in members):
            continue
        sorted_members = sorted(members)
        relevant_scores = [
            score
            for a, b, score in pair_scores
            if a in sorted_members and b in sorted_members
        ]
        avg_sim = round(sum(relevant_scores) / len(relevant_scores), 4) if relevant_scores else 0.85
        clusters.append(
            DuplicateClusterResult(
                cluster_type="near",
                similarity=avg_sim,
                canonical_candidate_url=_pick_canonical(sorted_members, page_meta),
                urls=sorted_members,
            )
        )

    return clusters
