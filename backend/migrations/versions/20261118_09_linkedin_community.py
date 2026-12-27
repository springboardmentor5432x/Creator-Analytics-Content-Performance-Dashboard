"""Add LinkedIn Community credential isolation and OAuth consumption."""
from alembic import op
import sqlalchemy as sa


revision = "20261118_09"
down_revision = "20261110_08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "linkedin_community_credentials" not in tables:
        op.create_table(
            "linkedin_community_credentials",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("social_account_id", sa.Integer(), nullable=False),
            sa.Column("provider_account_id", sa.String(length=255), nullable=False),
            sa.Column("encrypted_access_token", sa.Text(), nullable=False),
            sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
            sa.Column("token_type", sa.String(length=40), nullable=False, server_default="Bearer"),
            sa.Column("scopes", sa.JSON(), nullable=False, server_default="[]"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("profile_data", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["social_account_id"], ["social_accounts.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("social_account_id", name="uq_linkedin_community_credential_account"),
        )
    columns = {column["name"] for column in sa.inspect(bind).get_columns("oauth_states")} if "oauth_states" in tables else set()
    if "consumed_at" not in columns:
        with op.batch_alter_table("oauth_states") as batch_op:
            batch_op.add_column(sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    pass
