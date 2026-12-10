from datetime import datetime

from pydantic import BaseModel, Field


class SettingItemResponse(BaseModel):
    key: str
    category: str
    label: str
    description: str
    is_secret: bool
    has_value: bool
    value: str
    updated_at: datetime | None = None


class SettingsListResponse(BaseModel):
    items: list[SettingItemResponse]


class SettingsUpdateRequest(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)
