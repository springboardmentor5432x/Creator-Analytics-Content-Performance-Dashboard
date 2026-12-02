"""add daily YouTube analytics snapshots

Revision ID: a91c7d2e4f60
Revises: 7b13a4d9c621
Create Date: 2026-10-24
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "a91c7d2e4f60"
down_revision: Union[str, Sequence[str], None] = "7b13a4d9c621"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "youtube_analytics_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel_id", sa.String(length=100), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("subscriber_count", sa.Integer(), nullable=True),
        sa.Column("total_channel_views", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("video_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "channel_id", "snapshot_date", name="uq_youtube_snapshot_user_channel_date"),
    )
    op.create_index("ix_youtube_analytics_snapshots_user_id", "youtube_analytics_snapshots", ["user_id"])
    op.create_index("ix_youtube_analytics_snapshots_channel_id", "youtube_analytics_snapshots", ["channel_id"])
    op.create_index("ix_youtube_analytics_snapshots_snapshot_date", "youtube_analytics_snapshots", ["snapshot_date"])


def downgrade() -> None:
    op.drop_index("ix_youtube_analytics_snapshots_snapshot_date", table_name="youtube_analytics_snapshots")
    op.drop_index("ix_youtube_analytics_snapshots_channel_id", table_name="youtube_analytics_snapshots")
    op.drop_index("ix_youtube_analytics_snapshots_user_id", table_name="youtube_analytics_snapshots")
    op.drop_table("youtube_analytics_snapshots")
