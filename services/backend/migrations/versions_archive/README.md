# Archived migrations (pre-#219)

The 42 revisions that made up the Alembic chain before it was baselined, kept
for history. They end at `0039_add_equipment_heat_profile`.

**Alembic does not see these.** `script_location` in `alembic.ini` points at
`migrations/`, and Alembic reads revisions from `migrations/versions/` only. This
directory is deliberately a sibling of that one. Moving a file back into
`versions/` would give the chain a second base revision, and
`tests/test_migrations/test_migration_chain.py` fails if that happens.

## Why they were archived rather than fixed

Measured against a restored copy of the live database, `alembic upgrade head` on
this chain produced a database with **124 structural differences** from the one
the ORM models declare - wrong column types on `water.ph` and `mash.ph`, 27
indexes that live never had, 24 differently-named foreign keys, a column that no
model declares. The live schema, by contrast, matched `Base.metadata` exactly,
because `create_all` had been rebuilding it from the models on every boot for
months.

So the chain was the drifted artifact, not the database. Reconciling it item by
item was costed at roughly 40 model-file edits across two new revisions, to
preserve a history that had never once built the real schema. Replacing it with
a single baseline generated from the models was the cheaper and more honest
option.

The full measurement, every one of the 124 differences classified, and what the
baseline does with each, are recorded on issue #219.

## When you still need these files

- **Reading history.** Why a column exists, when a table arrived, what a data
  migration did. This is the only place that record lives.
- **Rebasing old work.** PR #296 carries six sibling `0040` revisions written
  against this chain; they get rewritten on top of the baseline in #219's T4.

What you must **not** do is run them. A database built by this chain cannot be
stamped onto the baseline - it genuinely has a different shape. Drop it and let
`alembic upgrade head` rebuild it. See `DEVELOPMENT_GUIDE.md`.
