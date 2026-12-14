"""Drop the dead plaintext ``user.password`` column (#386, design finding F5).

``Database/Models/users.py`` declared ``password = Column(String)`` next to
``hashed_password``, commented "kept for backwards compatibility". Nothing read
or wrote it: the only other occurrence in the backend was the baseline's own
``sa.Column('password', ...)``. ``PUT /users/{id}`` pops ``"password"`` out of
the request body and writes ``hashed_password``, and the response schema has
always excluded it.

Live has 1 user, whose ``password`` is NULL and whose ``hashed_password`` is set,
so the drop changes no row's meaning and login keeps working. It also should not
survive into the open-source release (#360): a published schema with a column
named ``password`` next to ``hashed_password`` invites somebody to use it.

The downgrade re-adds the column as nullable. It cannot restore values, because
there were none to lose.

Revision ID: 0051_drop_user_password
Revises: 0050_substitute_fk_actions
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0051_drop_user_password"
down_revision = "0050_substitute_fk_actions"
branch_labels = None
depends_on = None

TABLE = "user"
COLUMN = "password"


def _has_column(bind) -> bool:
    insp = sa.inspect(bind)
    if not insp.has_table(TABLE):
        return False
    return COLUMN in [c["name"] for c in insp.get_columns(TABLE)]


def upgrade() -> None:
    if _has_column(op.get_bind()):
        with op.batch_alter_table(TABLE, schema=None) as batch_op:
            batch_op.drop_column(COLUMN)


def downgrade() -> None:
    if not _has_column(op.get_bind()):
        with op.batch_alter_table(TABLE, schema=None) as batch_op:
            batch_op.add_column(sa.Column(COLUMN, sa.String(), nullable=True))
