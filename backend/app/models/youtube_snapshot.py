
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    BigInteger,
    String,
    UniqueConstraint,
    func,
)
from app.database import Base


class YouTubeAnalyticsSnapshot(Base):
    __tablename__ = "youtube_analytics_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "channel_id",
            "snapshot_date",
            name="uq_youtube_snapshot_user_channel_date",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel_id = Column(String(100), nullable=False, index=True)
    snapshot_date = Column(Date, nullable=False, index=True)

    # BIGINT supports YouTube's large channel statistics.
    subscriber_count = Column(BigInteger, nullable=True)
    total_channel_views = Column(BigInteger, nullable=False, default=0)

    # The video count can remain INTEGER.
    video_count = Column(Integer, nullable=False, default=0)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
