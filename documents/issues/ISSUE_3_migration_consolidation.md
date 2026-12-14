# Issue #3 — Remove runtime schema creation / consolidate migrations

## Validated analysis (tested against a copy of the live prod DB, 2026-06-06)

The root problem behind #3 is broader than "remove `create_all`". Findings from a
real prod snapshot loaded into a throwaway Postgres:

### 1. Migration history is tangled — multiple trees and heads
- **Three** migration directories exist: `alembic/` (root) and
  `services/backend/alembic/` are **stale/unused**; the canonical one is
  `services/backend/migrations/` (`script_location = migrations` in
  `services/backend/alembic.ini`).
- The canonical tree has **two heads** (`0032_add_batch_tasks` and
  `0034_ingredient_sourcing`) plus a dead parallel lineage:
  `0033.down_revision = ec2bebd571de` (a `merge_all_heads`) instead of `0032`,
  and an orphan `84e86493f0d8 → add_*` set. Prod (on the `00xx` chain) can never
  reach that lineage.

### 2. Prod schema is *ahead* of its alembic pointer
- `alembic_version = 0029_recipe_stock_links`, but tables from `0030`/`0031`
  (`order_attachments`, `batch_schedule`) **already exist** — created by runtime
  `create_all`, not migrations. So a plain `alembic upgrade` from `0029` fails
  with "relation already exists". **A stamp is unavoidable.**

### 3. `create_all` silently skips column adds → a real prod bug
- `Base.metadata.create_all(checkfirst=True)` only creates **missing tables**,
  never **missing columns**. Result: **`batch_tasks.parent_id` (migration
  `0033`) is missing in prod** — the task-hierarchy feature is quietly broken.
  Any future column-add migration would be skipped the same way.

### 4. Model ↔ prod drift is small (good news)
`compare_metadata(models, prod_copy)` → only 10 diffs: the missing
`batch_tasks.parent_id` (+ its index/FK), and two leftover tables
(`ingredient_substitute_groups`, `ingredient_substitute_entries`) present in the
DB but no longer in the models. A clean baseline is therefore feasible.

## Proposed runbook (coordinated, low-risk)
1. **Repo cleanup (PR):** delete the two stale trees (`alembic/`,
   `services/backend/alembic/`); linearize the canonical tree
   (`0033.down_revision → 0032`, delete the orphan
   `ec2bebd571de`/`84e86493f0d8`/`add_*` files) → single head.
2. **Decide the two leftover tables:** either re-register the
   `ingredient_substitute_*` models (if the feature is live — there is an
   endpoint) or add a migration to drop them.
3. **Fix the prod gap:** `ALTER TABLE batch_tasks ADD COLUMN parent_id …`
   (+ index + FK) on prod.
4. **Reconcile alembic:** `alembic stamp <single-head>` on prod (schema already
   matches; no DDL replays).
5. **Switch startup:** replace `Base.metadata.create_all(...)` with
   `alembic upgrade head` in `main.py` lifespan — *only after* step 4, else the
   next deploy fails.
6. **Redeploy** and verify `alembic current` == head and `parent_id` exists.

Steps 3–6 are a coordinated prod operation (stamp + redeploy), best done
together rather than via a merge alone.

## How this was validated
- Loaded the `post-recovery` prod snapshot into a throwaway `postgres:16`.
- `alembic_version` confirmed `0029_recipe_stock_links`; 67 tables.
- Drift measured with `alembic.autogenerate.compare_metadata(models, db)` → 10 diffs.
- Confirmed `batch_tasks.parent_id` absent in the copy despite being in the model.
