"""add YouTube channel ID to creator profiles

Revision ID: 7b13a4d9c621
Revises: 46401dc40811
Create Date: 2026-10-24
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "7b13a4d9c621"
down_revision: Union[str, Sequence[str], None] = "46401dc40811"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("creator_profiles", sa.Column("youtube_channel_id", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("creator_profiles", "youtube_channel_id")
