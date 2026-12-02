
from typing import Literal

from pydantic import BaseModel, Field


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    platform: str = Field(min_length=1, max_length=50)
    status: Literal["Planning", "Active", "Completed", "Paused", "Cancelled"] = "Planning"
    reach: int = Field(default=0, ge=0)
    engagement: int = Field(default=0, ge=0)
    spend: float = Field(default=0, ge=0)
    conversions: int = Field(default=0, ge=0)
    revenue: float = Field(default=0, ge=0)
    description: str | None = None
