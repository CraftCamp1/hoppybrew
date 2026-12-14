#!/bin/sh
# An order-independent snapshot of every row in a PostgreSQL database.
#
# Written for the migration proof T8 (#403) needed and kept because every
# release since 8 has needed the same thing: "the upgrade changed nothing but
# these columns" and "the downgrade put it back exactly".
#
# Why not `pg_dump --data-only`
# -----------------------------
# Two reasons it cannot answer that question on its own:
#
#   1. **Row order is physical, not logical.** A data migration that UPDATEs a
#      row rewrites it to the end of the heap, so the dump's line order changes
#      for rows whose contents did not. T8's six updated batches moved, and the
#      diff was 67 KB of rows that were in fact identical.
#   2. **Values span lines.** A TEXT column holding a multi-paragraph brewing
#      note makes one INSERT span 60 lines, so neither `grep -v` nor `sort`
#      can treat a row as a unit.
#
# One JSON object per row fixes both: `to_jsonb` escapes the newlines, so a row
# is exactly one line, and sorting the lines makes the comparison independent
# of physical order. Keys inside a JSON object are ordered by PostgreSQL, so two
# snapshots of the same data are byte-identical.
#
# Usage:
#   tools/db_snapshot.sh <container> [database] > snapshot.jsonl
#   diff before.jsonl after.jsonl
#
# Each line is `<table>\t<row as JSON>`. A new column appears inside the JSON
# of the table that gained it and nowhere else, so a diff names the change
# rather than restating the row.
set -eu

CONTAINER="${1:?usage: db_snapshot.sh <container> [database]}"
DATABASE="${2:-hoppybrew_db}"

# Every ordinary table in `public`, including `alembic_version` -- the schema
# version is part of the state being compared, not noise to be filtered out.
TABLES=$(
    docker exec "$CONTAINER" psql -U postgres -d "$DATABASE" -At -c \
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
)

for table in $TABLES; do
    # `ORDER BY 1` on the rendered JSON rather than on a primary key: not every
    # table in this schema has one, and the text ordering is deterministic for
    # any table that does not.
    docker exec "$CONTAINER" psql -U postgres -d "$DATABASE" -At -c \
        "SELECT to_jsonb(t)::text FROM \"$table\" t ORDER BY 1" |
        sed "s/^/$table\t/"
done
