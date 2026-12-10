import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DiscoverySourceCreate(BaseModel):
    client_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=200)
    source_type: str = Field(
        ...,
        pattern="^(rss|sitemap|web_search|spider_gap|gsc_opportunities)$",
    )
    url_or_query: str = Field(default="", max_length=2048)
    config: dict = Field(default_factory=dict)
    is_active: bool = True
    auto_publish: bool = False
    schedule_cron: str | None = Field(default=None, max_length=64)


class DiscoverySourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    url_or_query: str | None = Field(default=None, max_length=2048)
    config: dict | None = None
    is_active: bool | None = None
    auto_publish: bool | None = None
    schedule_cron: str | None = None


class DiscoverySourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    name: str
    source_type: str
    url_or_query: str
    config: dict
    is_active: bool
    auto_publish: bool
    schedule_cron: str | None
    last_checked_at: datetime | None
    created_at: datetime


class CardTemplateCreate(BaseModel):
    client_id: uuid.UUID | None = None
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    schema_type: str = Field(default="Article", max_length=80)
    fields_schema: list[dict] = Field(default_factory=list)
    prompt_instructions: str = ""
    output_format: str = Field(default="markdown", pattern="^(markdown|html)$")


class CardTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID | None
    name: str
    description: str
    schema_type: str
    fields_schema: list
    prompt_instructions: str
    output_format: str
    created_at: datetime


class AgentRunCreate(BaseModel):
    client_id: uuid.UUID
    source_id: uuid.UUID | None = None
    template_id: uuid.UUID | None = None
    max_cards: int = Field(default=3, ge=1, le=10)


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    source_id: uuid.UUID | None
    template_id: uuid.UUID | None
    status: str
    current_step: str
    items_discovered: int
    cards_created: int
    tokens_used: int
    estimated_cost_usd: float
    logs: list
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class ContentCardUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(draft|in_review|approved|published)$")
    title: str | None = Field(default=None, min_length=1, max_length=300)
    slug: str | None = Field(default=None, min_length=1, max_length=300)
    meta_title: str | None = Field(default=None, max_length=160)
    meta_description: str | None = Field(default=None, max_length=320)
    structured_fields: dict | None = None
    markdown_body: str | None = None
    tags: list[str] | None = None
    categories: list[str] | None = None


class ContentCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    run_id: uuid.UUID | None
    source_id: uuid.UUID | None
    template_id: uuid.UUID | None
    status: str
    source_fingerprint: str
    relevance_score: float
    title: str
    slug: str
    meta_title: str
    meta_description: str
    structured_fields: dict
    markdown_body: str
    html_body: str
    json_ld: dict
    tags: list
    categories: list
    citations: list
    internal_links: list
    published_url: str | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PublishConnectorCreate(BaseModel):
    client_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=200)
    connector_type: str = Field(..., pattern="^(wordpress|webhook|markdown_git)$")
    endpoint_url: str = Field(default="", max_length=2048)
    config: dict = Field(default_factory=dict)
    credentials: dict = Field(default_factory=dict)
    is_active: bool = True


class PublishConnectorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    name: str
    connector_type: str
    endpoint_url: str
    config: dict
    is_active: bool
    created_at: datetime


class PublishCardRequest(BaseModel):
    connector_id: uuid.UUID
