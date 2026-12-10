import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SiteCreate(BaseModel):
    domain: str = Field(..., min_length=1, max_length=255)
    gsc_property: str | None = Field(default=None, max_length=255)


class SiteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    domain: str
    gsc_property: str | None
    created_at: datetime


class CompetitorCreate(BaseModel):
    domain: str = Field(..., min_length=1, max_length=255)
    notes: str | None = None


class CompetitorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_id: uuid.UUID
    domain: str
    notes: str | None
    created_at: datetime


class ClientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=200)
    notes: str | None = None


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = None


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    notes: str | None
    created_at: datetime
    updated_at: datetime
    sites: list[SiteResponse] = Field(default_factory=list)
    competitors: list[CompetitorResponse] = Field(default_factory=list)
