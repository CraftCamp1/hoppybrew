"""Our own category tree and tags on supplier products (#711).

``supplier_products.category`` is coarse (950 of 1235 rows were
``equipment`` on 13 Dec 2026) and other code relies on it, so it stays.
This adds a shop-like layer beside it, filled from the shop's own category
path, the name and the coarse category by ``modules/product_taxonomy.py``:

========================  ==============  =====================================
column                    type            meaning
========================  ==============  =====================================
``taxonomy_category``     VARCHAR(40)     our category ("kegging")
``taxonomy_subcategory``  VARCHAR(40)     our subcategory ("couplers")
``taxonomy_source``       VARCHAR(10)     what decided: path, name, coarse, none
``taxonomy_version``      INTEGER         the rules' version that classified it
========================  ==============  =====================================

and a table ``supplier_product_tags`` (``product_id``, ``tag``), one row per
tag ("tc-1.5", "ball-lock", "line-8mm"...), primary key on both, an index on
``tag``, rows deleted with their product. Index ``ix_sp_taxonomy`` on
(``taxonomy_category``, ``taxonomy_subcategory``) serves the products page's
filter.

**Data step**: every existing row is classified and tagged once, here, with
the rules as they are in this release (so the products page has categories
the moment the deploy is up). Later rule changes are applied by
``tools/reclassify_products.py`` and by the scraper on its next run, which
classifies every product it writes. If the module cannot be imported (a
future release renamed it), the step is skipped with a warning and the
columns stay NULL until then: nothing reads them as required.

Safe to re-run: a column, table or index that is there already is not added
again, and the data step only fills rows that have no category yet.

The downgrade drops the index, the table and the four columns: what is lost
is only what this revision computed (it can be computed again). The count of
classified rows is logged first.

Must run after ``0092_colour_source`` (#558).

Revision ID: 0093_product_taxonomy
Revises: 0092_colour_source
Create Date: 2026-12-13
"""

import json
import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0093_product_taxonomy"
down_revision = "0092_colour_source"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "supplier_products"
TAGS = "supplier_product_tags"
INDEX = "ix_sp_taxonomy"
TAG_INDEX = "ix_supplier_product_tags_tag"
BATCH = 500


def _new_columns():
    return [
        sa.Column("taxonomy_category", sa.String(40), nullable=True),
        sa.Column("taxonomy_subcategory", sa.String(40), nullable=True),
        sa.Column("taxonomy_source", sa.String(10), nullable=True),
        sa.Column("taxonomy_version", sa.Integer(), nullable=True),
    ]


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def _indexes(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {index["name"] for index in insp.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table(TABLE):
        return
    present = _columns(insp, TABLE)
    for column in _new_columns():
        if column.name not in present:
            op.add_column(TABLE, column)
    if INDEX not in _indexes(insp, TABLE):
        op.create_index(INDEX, TABLE, ["taxonomy_category", "taxonomy_subcategory"])
    if not insp.has_table(TAGS):
        op.create_table(
            TAGS,
            sa.Column(
                "product_id",
                sa.Integer(),
                sa.ForeignKey(f"{TABLE}.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("tag", sa.String(40), nullable=False),
            sa.PrimaryKeyConstraint("product_id", "tag"),
        )
    if TAG_INDEX not in _indexes(sa.inspect(bind), TAGS):
        op.create_index(TAG_INDEX, TAGS, ["tag"])
    _classify_existing(bind)


def _classify_existing(bind) -> None:
    try:
        from modules.product_taxonomy import CLASSIFIER_VERSION, classify
    except Exception as exc:  # pragma: no cover - a later release moved it
        log.warning("0093: product taxonomy not importable (%s); rows stay unclassified", exc)
        return
    rows = bind.execute(
        sa.text(
            f"SELECT id, name, category, product_data FROM {TABLE} "
            "WHERE taxonomy_subcategory IS NULL ORDER BY id"
        )
    ).fetchall()
    update = sa.text(
        f"UPDATE {TABLE} SET taxonomy_category = :category, taxonomy_subcategory = :sub, "
        "taxonomy_source = :source, taxonomy_version = :version WHERE id = :id"
    )
    insert = sa.text(f"INSERT INTO {TAGS} (product_id, tag) VALUES (:id, :tag)")
    clear = sa.text(f"DELETE FROM {TAGS} WHERE product_id = :id")
    updates, tags, ids = [], [], []
    for row in rows:
        data = row.product_data
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                data = None
        path = data.get("shop_category_path") if isinstance(data, dict) else None
        result = classify(row.name, path, row.category)
        updates.append({
            "id": row.id, "category": result.category, "sub": result.subcategory,
            "source": result.source, "version": CLASSIFIER_VERSION,
        })
        ids.append({"id": row.id})
        tags.extend({"id": row.id, "tag": tag} for tag in result.tags)
    for start in range(0, len(updates), BATCH):
        bind.execute(update, updates[start:start + BATCH])
        bind.execute(clear, ids[start:start + BATCH])
    for start in range(0, len(tags), BATCH):
        bind.execute(insert, tags[start:start + BATCH])
    log.info("0093: classified %d supplier product(s), %d tag(s)", len(updates), len(tags))


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    present = _columns(insp, TABLE)
    if "taxonomy_subcategory" in present:
        held = bind.execute(
            sa.text(f"SELECT count(*) FROM {TABLE} WHERE taxonomy_subcategory IS NOT NULL")
        ).scalar()
        if held:
            log.warning(
                "0093 downgrade: %d supplier product(s) lose their category and tags "
                "(computed; the next upgrade computes them again)",
                held,
            )
    if insp.has_table(TAGS):
        if TAG_INDEX in _indexes(insp, TAGS):
            op.drop_index(TAG_INDEX, table_name=TAGS)
        op.drop_table(TAGS)
    if INDEX in _indexes(insp, TABLE):
        op.drop_index(INDEX, table_name=TABLE)
    names = [column.name for column in _new_columns() if column.name in present]
    if names:
        with op.batch_alter_table(TABLE) as batch:
            for name in names:
                batch.drop_column(name)
