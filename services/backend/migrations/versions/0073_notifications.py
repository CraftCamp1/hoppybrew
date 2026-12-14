"""notification_settings + notification_log: optional ntfy push notifications.

Two new tables, nothing else touched. A brewer who never opens the
Notifications card has no row in ``notification_settings`` and HoppyBrew makes
no outbound call for them, so **on live this changes no behaviour** until a
server and topic are typed in.

``notification_settings.access_token`` is a write credential for somebody's
ntfy topic and gets its own column for the same reason ``devices.brewfather_url``
did (0062): the response schemas can leave a column out by construction.

``notification_log.dedupe_key`` is unique. That constraint *is* the
"send once" guarantee for brew-day alarms (two tabs, a reload) and for the
device-quiet check (two scheduler passes): the INSERT that claims an event fails
for everybody but the first.

No new environment variable: an operator may not be able to add env vars on
upgrade, so a release that needs one to start cannot be deployed. Everything is
configured per user in the UI.

Guarded on the tables already existing, so a re-run is a no-op.

Revision ID: 0073_notifications
Revises: 0072_recipe_batch_owner
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0073_notifications"
down_revision = "0072_recipe_batch_owner"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())

    if not insp.has_table("notification_settings"):
        op.create_table(
            "notification_settings",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("server_url", sa.Text(), nullable=True),
            sa.Column("topic", sa.String(length=200), nullable=True),
            sa.Column("access_token", sa.Text(), nullable=True),
            sa.Column("app_url", sa.Text(), nullable=True),
            sa.Column("events", sa.JSON(), nullable=True),
            sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_status", sa.String(length=16), nullable=True),
            sa.Column("last_detail", sa.String(length=200), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_notification_settings_id", "notification_settings", ["id"], unique=False
        )
        op.create_index(
            "ix_notification_settings_user_id",
            "notification_settings",
            ["user_id"],
            unique=True,
        )

    if not insp.has_table("notification_log"):
        op.create_table(
            "notification_log",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("dedupe_key", sa.String(length=255), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("batch_id", sa.Integer(), nullable=True),
            sa.Column("event", sa.String(length=40), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("dedupe_key", name="uq_notification_log_dedupe_key"),
        )
        op.create_index(
            "ix_notification_log_id", "notification_log", ["id"], unique=False
        )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("notification_log"):
        op.drop_index("ix_notification_log_id", table_name="notification_log")
        op.drop_table("notification_log")
    if insp.has_table("notification_settings"):
        op.drop_index(
            "ix_notification_settings_user_id", table_name="notification_settings"
        )
        op.drop_index("ix_notification_settings_id", table_name="notification_settings")
        op.drop_table("notification_settings")
