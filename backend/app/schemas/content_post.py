
from typing import Literal

from pydantic import BaseModel, Field


class ContentPostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content_type: Literal["Video", "Image", "Reels/Shorts", "Carousel"]
    platform: str = Field(min_length=1, max_length=50)
    campaign_id: int | None = Field(default=None, gt=0)
