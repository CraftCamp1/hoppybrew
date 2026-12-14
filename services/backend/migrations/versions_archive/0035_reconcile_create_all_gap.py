"""Reconcile the migration chain with the models (issue #115).

Twelve whole tables and a handful of columns existed only because the app runs
``create_all`` at startup — no migration ever created them — so a database built
purely from ``alembic upgrade head`` was missing them. This migration closes
that gap by materialising exactly those missing objects **from the model
metadata** (so types/FKs/enums match the models precisely, and the PG enum types
autogenerate can't emit are created by ``create_all``).

Scope: only objects the migration chain lacked entirely. Residual cosmetic drift
that ``alembic check`` still reports (e.g. ``water`` ion columns are Integer in
older migrations vs Numeric in the model, index naming) is intentionally left
for a follow-up — it doesn't affect which tables/columns exist. The live deploy
still uses ``create_all``; this only makes a from-scratch migration build match
the models.

The missing set was computed (2026-06-09) by diffing a fresh ``upgrade head``
Postgres against ``Base.metadata``.
"""

from alembic import op
import sqlalchemy as sa


revision = "0035_reconcile_create_all_gap"
down_revision = "0034_ingredient_sourcing"
branch_labels = None
depends_on = None


_MISSING_TABLES = [
    "user",
    "app_settings",
    "style_guideline_sources",
    "style_categories",
    "beer_styles",
    "beer_style_refresh_runs",
    "yeast_strains",
    "yeast_harvests",
    "fermentation_readings",
    "product_price_history",
    "recipe_attachments",
    "batch_schedule",
]

_MISSING_COLUMNS = {
    "batches": ["brewfather_data"],
    "devices": ["api_token_encrypted", "token_salt"],
    "equipment": ["image_url"],
    "inventory_yeasts": [
        "current_viability", "expiry_date", "generation", "harvest_id",
        "last_viability_check", "manufacture_date", "yeast_strain_id",
    ],
    "library_fermentables": ["aliases", "manufacturer_url"],
    "library_hops": ["aliases", "manufacturer_url"],
    "library_miscs": ["aliases"],
    "library_yeasts": ["aliases", "manufacturer_url", "name_local"],
    "recipes": ["image_url", "style_id"],
}


def _metadata():
    from database import Base
    import Database.Models  # noqa: F401  (register all tables on Base.metadata)

    return Base.metadata


def _server_default(col):
    sd = col.server_default
    if sd is None:
        return None
    return getattr(sd, "arg", None)


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    md = _metadata()
    existing = set(insp.get_table_names())

    # Create the whole missing tables exactly as the models define them
    # (create_all resolves inter-table FKs and creates any PG enum types).
    to_create = [
        md.tables[t] for t in _MISSING_TABLES if t in md.tables and t not in existing
    ]
    if to_create:
        md.create_all(bind=bind, tables=to_create)

    # Add columns missing from otherwise-present tables, mirroring the model.
    for table, cols in _MISSING_COLUMNS.items():
        if table not in md.tables or not insp.has_table(table):
            continue
        present = {c["name"] for c in insp.get_columns(table)}
        for cname in cols:
            if cname in present:
                continue
            mcol = md.tables[table].columns.get(cname)
            if mcol is None:
                continue
            fks = [
                sa.ForeignKey(next(iter(mcol.foreign_keys)).target_fullname)
            ] if mcol.foreign_keys else []
            op.add_column(
                table,
                sa.Column(
                    cname,
                    mcol.type.copy() if hasattr(mcol.type, "copy") else mcol.type,
                    *fks,
                    nullable=mcol.nullable,
                    server_default=_server_default(mcol),
                ),
            )


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for table, cols in _MISSING_COLUMNS.items():
        if not insp.has_table(table):
            continue
        present = {c["name"] for c in insp.get_columns(table)}
        for cname in cols:
            if cname in present:
                op.drop_column(table, cname)
    for t in reversed(_MISSING_TABLES):
        if insp.has_table(t):
            op.drop_table(t)
