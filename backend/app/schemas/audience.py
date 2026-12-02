
from pydantic import BaseModel, Field


class AudienceRecordCreate(BaseModel):
    country: str = Field(min_length=1, max_length=100)
    audience_count: int = Field(ge=0)
    platform: str = Field(min_length=1, max_length=50)
