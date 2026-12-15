"""A starter ingredient library for a brand-new database (release 2.1.0).

A fresh install used to come up with an empty library: 0 fermentables, hops,
yeasts and miscs, and 0 yeast strains. This revision gives a **brand-new**
database a small generic library, written for HoppyBrew and free to reuse
(``seeds/starter_library_data.py``):

* ``library_fermentables``: 24 -- base, crystal and roasted malts, adjuncts,
  sugars and extracts;
* ``library_hops``: 20 classic non-proprietary varieties;
* ``library_yeasts``: 10 generic yeast types, no lab or product code;
* ``library_miscs``: 6 -- kettle finings, two salts, lactic acid, yeast
  nutrient, Campden tablets;
* ``yeast_strains``: the same 10 generic yeast types.

**It is a migration, not a boot-time seeder**, for the reason ``0042`` gives:
it runs exactly once per database, so a starter entry the brewer deletes stays
deleted. Alembic's version row is the marker.

**Unlike ``0042`` it looks at the database first, and seeds only a brand-new
one**: no rows in ``user``, ``recipes`` or any of the five tables above. A
database with any of them is an install somebody uses, and gets nothing --
not one row -- so an existing install upgrading to this revision is not
touched. ``0042`` could seed unconditionally because its catalog was missing
from every database it ran on; a starter library on top of a brewer's own
would mix generic rows in among theirs. On a fresh install the whole chain
runs before the app's startup creates the first admin account, so the check
sees an empty ``user`` table. Whether it seeded is logged.

An existing install that wants the starter set anyway runs
``python -m seeds starter_library``, which adds the entries whose names it
does not have yet.

The rows are ordinary library rows (no "built-in" flag exists or is needed):
editable and deletable through the same API as the brewer's own.

The downgrade leaves the rows where they are. The schema is unchanged by this
revision, so there is nothing structural to undo, and by the time anybody
downgrades the rows may be edited, priced or linked from stock items -- or,
on an install this revision skipped, be the brewer's own rows that happen to
share a starter name.

Revision ID: 0095_starter_library
Revises: 0094_brewday_volumes
Create Date: 2026-12-15
"""

import logging

from alembic import op


# revision identifiers, used by Alembic.
revision = "0095_starter_library"
down_revision = "0094_brewday_volumes"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    from seeds.starter_library import seed_fresh_database

    counts = seed_fresh_database(op.get_bind())
    if any(counts.values()):
        log.info(
            "Starter library seeded: %s",
            ", ".join(f"{count} {kind}" for kind, count in counts.items()),
        )
    else:
        log.info("Starter library skipped: the database is already in use")


def downgrade() -> None:
    # Deliberately nothing: see the module docstring.
    pass
