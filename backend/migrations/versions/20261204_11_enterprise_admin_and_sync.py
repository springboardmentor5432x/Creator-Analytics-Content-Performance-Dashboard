"""Add enterprise admin, sync job, error log, session, and platform settings tables."""

from alembic import op
import sqlalchemy as sa


revision = "20261204_11"
down_revision = "20261120_10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "users" in tables:
        cols = {c["name"] for c in inspector.get_columns("users")}
        with op.batch_alter_table("users") as batch_op:
            if "status" not in cols:
                batch_op.add_column(sa.Column("status", sa.String(length=20), nullable=False, server_default="active"))
            if "email_verified" not in cols:
                batch_op.add_column(sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
            if "deleted_at" not in cols:
                batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))

    if "sync_jobs" not in tables:
        op.create_table(
            "sync_jobs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("social_account_id", sa.Integer(), sa.ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=True),
            sa.Column("platform", sa.String(length=30), nullable=False),
            sa.Column("trigger_type", sa.String(length=20), nullable=False, server_default="manual"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
            sa.Column("records_processed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("records_failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_category", sa.String(length=60), nullable=True),
            sa.Column("error_details", sa.Text(), nullable=True),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("next_scheduled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "application_errors" not in tables:
        op.create_table(
            "application_errors",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="error"),
            sa.Column("component", sa.String(length=60), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("platform", sa.String(length=30), nullable=True),
            sa.Column("correlation_id", sa.String(length=64), nullable=True),
            sa.Column("error_category", sa.String(length=60), nullable=True),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("resolution_status", sa.String(length=20), nullable=False, server_default="open"),
            sa.Column("resolution_note", sa.Text(), nullable=True),
            sa.Column("resolved_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "admin_notifications" not in tables:
        op.create_table(
            "admin_notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="info"),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("category", sa.String(length=40), nullable=False, server_default="system"),
            sa.Column("related_user_id", sa.Integer(), nullable=True),
            sa.Column("related_account_id", sa.Integer(), nullable=True),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "platform_settings" not in tables:
        op.create_table(
            "platform_settings",
            sa.Column("key", sa.String(length=80), primary_key=True),
            sa.Column("value", sa.JSON(), nullable=False),
            sa.Column("updated_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "user_sessions" not in tables:
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("session_jti", sa.String(length=64), unique=True, nullable=False),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=255), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    for tbl in ("user_sessions", "platform_settings", "admin_notifications", "application_errors", "sync_jobs"):
        op.drop_table(tbl)
