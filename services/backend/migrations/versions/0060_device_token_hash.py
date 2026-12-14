"""devices.token_hash: the stored form of a device's ingest token.

``token_hash`` is the SHA-256 hex digest (64 characters) of a random per-device
token; ``token_set_at`` records when it was issued, so the UI can say "token set
on the 21st" without ever being able to show the token itself.

Why a digest and not the encryption this table was already prepared for
(``api_token_encrypted`` + ``token_salt``, dropped in 0061): the server only
ever needs to **verify** a token, never read one back. Encryption would buy a
capability nobody wants, at the price of a ``DEVICE_TOKEN_KEY`` that a
deployment may not be given -- an operator may not be able to add env vars on
upgrade, and a release that needs a new environment variable to start cannot be
deployed. A digest needs no key, so this whole feature adds no required
configuration.

Why **unique and indexed**, i.e. why a deterministic digest rather than a salted
bcrypt hash: the ingest request identifies the device *by the token it
presents*. The ``name`` and ``ID`` an iSpindel sends are device-side settings
that anyone holding the device can change, so they must not be part of the auth
path -- which means the lookup has to be ``WHERE token_hash = :digest``, and a
per-row salt would make that impossible. The token has 256 bits of entropy from
``secrets``, so there is no low-entropy secret for a slow KDF to protect. UNIQUE
additionally makes it impossible for two devices to share a token by accident.

Nullable: a device may legitimately have no token (one configured but not yet
set up, or a type that does not report into HoppyBrew at all).

**On live this touches 0 rows** (``devices`` is empty on the 2026-10-21 04:20
dump). On a non-empty database every device gets NULL and a brewer presses
"Regenerate token" once per device -- there is nothing to migrate, because the
old columns are NULL everywhere they exist (see 0061).

Revision ID: 0060_device_token_hash
Revises: 0059_device_assignments
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0060_device_token_hash"
down_revision = "0059_device_assignments"
branch_labels = None
depends_on = None

TABLE = "devices"
HASH_COLUMN = "token_hash"
SET_AT_COLUMN = "token_set_at"
UNIQUE_NAME = "uq_devices_token_hash"


def _has_column(bind, column) -> bool:
    return column in [c["name"] for c in sa.inspect(bind).get_columns(TABLE)]


def upgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind, HASH_COLUMN):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(HASH_COLUMN, sa.String(length=64), nullable=True)
        )
        batch_op.add_column(
            sa.Column(SET_AT_COLUMN, sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_unique_constraint(UNIQUE_NAME, [HASH_COLUMN])


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, HASH_COLUMN):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_constraint(UNIQUE_NAME, type_="unique")
        batch_op.drop_column(SET_AT_COLUMN)
        batch_op.drop_column(HASH_COLUMN)
