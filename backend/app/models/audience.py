
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.database import Base


class AudienceRecord(Base):
    __tablename__ = "audience_records"

    id = Column(Integer, primary_key=True, index=True)
    country = Column(String(100), nullable=False)
    audience_count = Column(Integer, nullable=False, default=0)
    platform = Column(String(50), nullable=False)
    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
