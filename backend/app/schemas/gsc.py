import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class GscOAuthUrlResponse(BaseModel):
    auth_url: str


class GscOAuthCallbackRequest(BaseModel):
    client_id: uuid.UUID
    code: str = Field(..., min_length=1)
    redirect_uri: str | None = None


class GscPropertySelectRequest(BaseModel):
    client_id: uuid.UUID
    property_url: str = Field(..., min_length=3, max_length=512)
    sync_enabled: bool = True


class GscConnectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    property_url: str | None
    available_properties: list
    sync_enabled: bool
    last_synced_at: datetime | None
    created_at: datetime
    updated_at: datetime


class GscSyncRequest(BaseModel):
    client_id: uuid.UUID
    days: int = Field(default=28, ge=1, le=480)


class GscSyncResponse(BaseModel):
    client_id: uuid.UUID
    property_url: str
    rows_upserted: int
    synced_at: datetime


class ReportGenerateRequest(BaseModel):
    client_id: uuid.UUID
    end_date: date | None = None
    use_ai: bool = True


class ReportNotifyRequest(BaseModel):
    channels: list[str] = Field(..., min_length=1)
    email_to: str | None = None


class ReportShareRequest(BaseModel):
    enabled: bool = True


class WeeklyReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    period_start: date
    period_end: date
    previous_start: date
    previous_end: date
    summary_data: dict
    opportunities: list
    problems: list
    ai_executive_summary: str
    action_items: list
    markdown_body: str
    sent_channels: list
    share_token: str | None = None
    share_enabled: bool = False
    created_at: datetime
