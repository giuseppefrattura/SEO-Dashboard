import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CrawlConfigPayload(BaseModel):
    max_urls: int = Field(default=100, ge=1, le=2000)
    max_depth: int = Field(default=4, ge=0, le=10)
    rate_limit_rps: float = Field(default=5.0, gt=0.1, le=50.0)
    respect_robots: bool = True
    use_sitemap: bool = True
    similarity_threshold: float = Field(default=0.85, ge=0.5, le=0.99)
    render_js: bool = False
    js_wait_ms: int = Field(default=1500, ge=0, le=10000)


class CrawlCreateRequest(BaseModel):
    client_id: uuid.UUID
    site_id: uuid.UUID | None = None
    start_url: str = Field(..., min_length=4, max_length=2048)
    config: CrawlConfigPayload = Field(default_factory=CrawlConfigPayload)


class CrawlJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    site_id: uuid.UUID | None
    start_url: str
    status: str
    config: dict
    urls_discovered: int
    urls_crawled: int
    issues_critical: int
    issues_warning: int
    issues_info: int
    duplicate_clusters_count: int
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class CrawledPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    crawl_id: uuid.UUID
    url: str
    final_url: str
    depth: int
    discovered_from: str
    status_code: int
    ttfb_ms: float
    redirect_chain: list
    canonical_url: str | None
    title: str | None
    title_length: int
    meta_description: str | None
    meta_description_length: int
    meta_robots: str | None
    is_noindex: bool
    is_nofollow: bool
    rendered_with_js: bool = False
    headings: dict
    h1_count: int
    word_count: int
    internal_links_count: int
    external_links_count: int
    broken_links_count: int
    inlinks_count: int
    is_orphan: bool
    images_count: int
    images_missing_alt: int
    json_ld_types: list
    content_hash: str | None
    simhash: str | None
    top_keywords: list
    crawled_at: datetime


class CrawledPagesListResponse(BaseModel):
    total: int
    items: list[CrawledPageResponse]


class CrawlIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    crawl_id: uuid.UUID
    page_id: uuid.UUID | None
    url: str
    code: str
    severity: str
    message: str
    details: dict


class CrawlIssuesListResponse(BaseModel):
    total: int
    counts_by_code: dict[str, int]
    items: list[CrawlIssueResponse]


class DuplicateClusterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    crawl_id: uuid.UUID
    cluster_type: str
    similarity: float
    canonical_candidate_url: str
    urls: list[str]
    size: int


class KeywordGapRequest(BaseModel):
    competitor_domains: list[str] = Field(default_factory=list, max_length=3)
    csv_text: str | None = None
    gsc_queries: list[dict] = Field(default_factory=list)
    max_competitor_urls: int = Field(default=20, ge=1, le=100)


class KeywordGapResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    crawl_id: uuid.UUID
    client_id: uuid.UUID
    competitor_domains: list
    target_keywords: list
    gap_matrix: list
    cannibalization: list
    thin_content_opportunities: list
    created_at: datetime
