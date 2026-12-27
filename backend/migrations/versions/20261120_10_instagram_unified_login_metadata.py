"""Store Meta Unified Login credential metadata."""
from alembic import op
import sqlalchemy as sa


revision = "20261120_10"
down_revision = "20261118_09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "oauth_credentials" not in inspector.get_table_names():
        return
    columns = {
        column["name"]
        for column in inspector.get_columns("oauth_credentials")
    }
    if "provider_metadata" not in columns:
        with op.batch_alter_table("oauth_credentials") as batch_op:
            batch_op.add_column(
                sa.Column("provider_metadata", sa.JSON(), nullable=True)
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "oauth_credentials" not in inspector.get_table_names():
        return
    columns = {
        column["name"]
        for column in inspector.get_columns("oauth_credentials")
    }
    if "provider_metadata" in columns:
        with op.batch_alter_table("oauth_credentials") as batch_op:
            batch_op.drop_column("provider_metadata")
