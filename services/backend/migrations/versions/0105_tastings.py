"""Dated tastings: several for a batch instead of one.

One new table, ``tastings``: who tasted, when, a rating out of 100, notes and
flavours with an optional strength::

    [{"key": "soapy", "strength": 2}, {"key": "biscuit", "strength": null}]

``batch_id`` is nullable, for a drink that is not a batch; nothing writes such
a row yet.

**The rows.** Every batch with something in ``taste_notes``, ``taste_rating``
or ``taste_flavours`` gets one tasting that says the same. Its ``tasted_at``
is NULL, "date unknown": no column says when it was written, ``updated_at``
moves with every edit of the batch, and a Brewfather export has no date for its
tasting either. The strengths are null and so is ``user_id``, for the same
reason. The batch's own columns are not touched and stay: the app keeps them
equal to the latest tasting.

Safe to re-run: a table that is there is left alone, and a batch that has a
tasting gets no second one.

**The downgrade** leaves each batch its latest tasting in its own columns and
drops the table. The app keeps the two equal, so there is normally nothing to
write. Columns that say what no tasting says were written in SQL after the
upgrade, are the only copy of it, and stay. The earlier tastings, the dates and
the strengths are lost; it logs how many tastings that is.

If another revision is merged on top of ``0104_ai_chat`` before this one, only
``down_revision`` below changes: point it at that revision. The test for this
revision reads its parent from here.

Revision ID: 0105_tastings
Revises: 0104_ai_chat
Create Date: 2026-12-23
"""

import json
import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0105_tastings"
down_revision = "0104_ai_chat"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

batches = sa.table(
    "batches",
    sa.column("id", sa.Integer),
    sa.column("taste_notes", sa.Text),
    sa.column("taste_rating", sa.SmallInteger),
    sa.column("taste_flavours", sa.JSON(none_as_null=True)),
)
tastings = sa.table(
    "tastings",
    sa.column("id", sa.Integer),
    sa.column("batch_id", sa.Integer),
    sa.column("tasted_at", sa.DateTime(timezone=True)),
    sa.column("rating", sa.SmallInteger),
    sa.column("notes", sa.Text),
    sa.column("flavours", sa.JSON(none_as_null=True)),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)


def _keys(value) -> list:
    """The flavour keys in a stored list, whatever the column holds.

    Items are keys (``batches``) or ``{"key", "strength"}`` (``tastings``).
    """
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if not isinstance(value, list):
        return []
    keys = (item.get("key") if isinstance(item, dict) else item for item in value)
    return list(dict.fromkeys(key for key in keys if isinstance(key, str) and key))


def _create() -> None:
    op.create_table(
        "tastings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "batch_id", sa.Integer(), sa.ForeignKey("batches.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tasted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rating", sa.SmallInteger(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("flavours", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 100)", name="ck_tastings_rating"
        ),
    )
    op.create_index("ix_tastings_batch_id", "tastings", ["batch_id"])
    op.create_index("ix_tastings_user_id", "tastings", ["user_id"])


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("tastings"):
        _create()
    copied = 0
    rows = bind.execute(
        sa.select(batches)
        .where(~sa.exists().where(tastings.c.batch_id == batches.c.id))
        .order_by(batches.c.id)
    ).mappings().all()
    for row in rows:
        keys = _keys(row["taste_flavours"])
        notes = row["taste_notes"] if (row["taste_notes"] or "").strip() else None
        if notes is None and row["taste_rating"] is None and not keys:
            continue
        bind.execute(
            sa.insert(tastings).values(
                batch_id=row["id"],
                tasted_at=None,
                rating=row["taste_rating"],
                notes=notes,
                flavours=[{"key": key, "strength": None} for key in keys] or None,
                created_at=sa.func.now(),
                updated_at=sa.func.now(),
            )
        )
        copied += 1
    log.info("0105: %d batch(es) had a tasting; its date is not known", copied)


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("tastings"):
        return
    by_batch, lost = {}, 0
    for row in bind.execute(
        sa.select(tastings).order_by(
            tastings.c.batch_id,
            tastings.c.tasted_at.desc().nulls_last(),
            tastings.c.id.desc(),
        )
    ).mappings().all():
        if row["batch_id"] is None:
            lost += 1
        else:
            by_batch.setdefault(row["batch_id"], []).append(
                (row["notes"], row["rating"], _keys(row["flavours"]))
            )
    for batch in bind.execute(
        sa.select(batches).where(batches.c.id.in_(list(by_batch)))
    ).mappings().all():
        said = by_batch[batch["id"]]
        now = (batch["taste_notes"], batch["taste_rating"], _keys(batch["taste_flavours"]))
        if now != (None, None, []) and now not in said:
            # Written in SQL after the upgrade, and nowhere else: it stays.
            lost += len(said)
            continue
        lost += len(said) - 1
        if now != said[0]:
            notes, rating, keys = said[0]
            bind.execute(
                sa.update(batches).where(batches.c.id == batch["id"]).values(
                    taste_notes=notes, taste_rating=rating, taste_flavours=keys or None
                )
            )
    if lost:
        log.warning(
            "0105 downgrade: %d tasting(s) are deleted; each batch keeps one", lost
        )
    op.drop_table("tastings")
