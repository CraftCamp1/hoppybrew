"""Drop the dead device token columns.

Three columns go: ``devices.api_token`` (which the model has carried a
``# DEPRECATED`` comment on since it was written), ``api_token_encrypted`` and
``token_salt``.

They are not merely unused -- they are a trap. ``api_token`` is the column the
only existing writer (``create_device``) actually stored a token in, in
plaintext, while the model told the reader to use the encrypted one instead.
``api_token_encrypted``/``token_salt`` were the other half of a PBKDF2+Fernet
scheme that the device-ingest review found was never wired to anything: nothing
outside a single test imported ``utils/token_encryption.py``, which this release
deletes. ``0060`` replaced all three with one digest column that needs no key.

**0 rows touched, 0 values lost.** ``devices`` is empty on live (0 rows on the
2026-10-21 04:20 dump), and all three columns were NULL in all 0 of them.

Same argument as ``0051``'s ``user.password``, and the same reason for doing it
now rather than later: #360 publishes this schema. A public schema with a column
called ``api_token`` sitting next to a token digest invites the next contributor
to write a credential into it in the clear.

The downgrade re-adds all three as nullable. It cannot restore values, because
there were none to lose.

Revision ID: 0061_drop_device_tokens
Revises: 0060_device_token_hash
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0061_drop_device_tokens"
down_revision = "0060_device_token_hash"
branch_labels = None
depends_on = None

TABLE = "devices"
# (name, type factory) in the order the baseline declared them.
DROPPED = (
    ("api_token", lambda: sa.String()),
    ("api_token_encrypted", lambda: sa.Text()),
    ("token_salt", lambda: sa.String(length=64)),
)


def _columns(bind) -> set:
    return {c["name"] for c in sa.inspect(bind).get_columns(TABLE)}


def upgrade() -> None:
    present = _columns(op.get_bind())
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        for name, _ in DROPPED:
            if name in present:
                batch_op.drop_column(name)


def downgrade() -> None:
    present = _columns(op.get_bind())
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        for name, type_factory in DROPPED:
            if name not in present:
                batch_op.add_column(sa.Column(name, type_factory(), nullable=True))
