# HoppyBrew Seed Scripts

This directory (`services/backend/seeds/`) is the one home for scripts that
populate the HoppyBrew database with initial data. It is inside the backend, so
it ships in the image. A second tree at the repository root (`seeds/`) existed
until #229; it was never in the image and most of it no longer ran against the
schema. The two scripts from it that still worked and had no counterpart here
(`seed_suppliers.py`, `seed_references.py`) moved in; the rest was removed.
There is no supplier seed: add your shops in the app, or ship them in a plugin
(a plugin can register seeds of its own; see `modules/plugins.py`).

| Script | What it adds | Run (from `services/backend`, or in the container) |
|--------|--------------|-----------------------------------------------------|
| `starter_library.py` | The generic starter library's entries that are not there yet | `python -m seeds starter_library` |
| `seed_american_ipa.py` | One example recipe | `python -m seeds.seed_american_ipa` |
| `seed_yeast_strains.py` | 12 commercial yeast strains, with their labs' names and product codes | `python -m seeds.seed_yeast_strains` |
| `seed_references.py` | 8 links to third-party brewing sites and programs | `python -m seeds.seed_references` |

Every script here can be run twice and deletes nothing; that is the rule for
adding one. `seed_yeast_strains.py` and `seed_references.py` are opt-in and
never run on their own: the first names commercial products, the second
points at other people's sites, and neither belongs in every new install. Water profiles and fermentation templates are not seeded from here
(they come with the migrations, below), and beer and cider styles are loaded from the
Styles page (Refresh) or with `python -m tools.refresh_beer_styles`.

## Demo data (`python -m seeds demo`)

`demo.py` fills a database with a clearly fake brewery to look around in:
two users (`demo-brewer`, `demo-viewer`), a small self-written style table
(`demo_styles.py`, no BJCP or BA text), the ten recipes and the profiles of
`seed_data.py`, six beer batches (one in every phase, dated relative to
today), a demo iSpindel with a synthetic fermentation curve written through
the real ingest code, one cider recipe and one cider batch (juice, a treated
must, readings by hand, stabilised, back-sweetened and conditioning in a keg;
its steps are recorded through `modules/batch_steps.py`), a made-up "Example
Homebrew Shop" on `shop.example.com` with fifteen products, price history and
two past orders, and a few stock items.

| Command | What it does |
|---------|--------------|
| `python -m seeds demo` | Seed it (refused when it is already there) |
| `python -m seeds demo --remove` | Delete exactly the demo rows, nothing else |
| `HOPPYBREW_DEMO_DATA=true` | Seed it on startup, only when the database has no recipes |

Off by default. The demo users' passwords come from
`HOPPYBREW_DEMO_BREWER_PASSWORD` / `HOPPYBREW_DEMO_VIEWER_PASSWORD`, or are
generated and printed once (the command's output, or the container output on
first boot; never the log file). Demo rows carry a `[Demo] ` name prefix (the
style table has the guideline source `DEMO`, the shop is recognised by its
`shop.example.com` address), which is what `--remove` deletes. The demo is
the one seed here that is not "run twice, delete nothing": it refuses a second
run instead, and `--remove` deletes what it made.

## Seed strategy

HoppyBrew seeds data in two distinct ways, and it is important not to mix them:

1. **Script-based idempotent upserts (this directory).** The scripts in the
   table above check for existing rows before inserting and leave or update
   the record that is already present. They are safe to run repeatedly, never
   delete data, and do **not** run automatically in production — an operator
   runs them on demand.

2. **Migration-embedded seeds.** `migrations/versions/0042_seed_catalog.py`
   inserts the starter catalog (4 target water profiles, 4 fermentation
   templates) as part of `alembic upgrade head`; it carries what the archived
   revisions `0021`, `0024` and `0025` used to supply. It runs once, as the
   schema is applied. Use this mechanism only for reference/lookup data that
   every deployment needs; do **not** embed large or user-editable sample
   datasets in migrations.

   `migrations/versions/0095_starter_library.py` is the one exception, and
   guarded: it seeds the **starter ingredient library** (data in
   `starter_library_data.py`, written for HoppyBrew and free to reuse: 32
   fermentables, 20 hops, 10 yeasts, 12 miscs, and the same 10 yeast types as
   yeast strains; the juices, sweeteners and additives a cider needs are among
   them) only into a brand-new database -- no users, no recipes and
   an empty library. An existing install upgrading to it gets nothing, and an
   entry the brewer deletes stays deleted (the migration runs once). Such an
   install can add the set with `python -m seeds starter_library`, which adds
   only the names it does not have.

### `seed_data.py` and destructive resets

`services/backend/seed_data.py` builds a large sample dataset (recipes, batches,
inventory) for development. Its `clear_database()` helper DELETEs all recipes,
batches, and inventory, so it is gated behind explicit flags:

- `python seed_data.py` — seeds without deleting anything (safe default).
- `python seed_data.py --reset` — clears first, but **refuses** to run against a
  populated database and prints exactly what would be deleted.
- `python seed_data.py --reset --force` — clears a populated database and seeds.

Because it can wipe data, `seed_data.py` is a development helper and must never
be wired to run automatically against a production database.

## American IPA (BJCP 21A)

The `seed_american_ipa.py` script adds a comprehensive American IPA recipe to the database.

### Recipe Details

- **Style**: American IPA (BJCP 21A)
- **Batch Size**: 25L
- **Original Gravity (OG)**: 1.063
- **Final Gravity (FG)**: 1.014
- **IBU**: 55
- **Color**: 5.7 SRM (11 EBC), Morey of the grist below
- **ABV**: 6.4%
- **Efficiency**: 75%

### Ingredients

**Fermentables** (6 kg total):
- Pale Malt (2-Row): 5.0 kg
- Wheat Malt: 0.5 kg
- Crystal/Caramel 40L: 0.3 kg
- Vienna Malt: 0.2 kg

**Hops** (150g total):
- Cascade (60 min): 25g @ 5.5% AA
- Centennial (30 min): 20g @ 10% AA
- Citra (15 min): 30g @ 12% AA
- Simcoe (Flameout): 25g @ 13% AA
- Amarillo (Dry Hop, 5 days): 50g @ 9% AA

**Yeast**:
- SafAle US-05: 11.5g (Ale, Dry)

**Misc**:
- Irish Moss (15 min): 5g
- Yeast Nutrient (10 min): 2g

## Running the Seed Script

### For Testing (SQLite)

```bash
cd /path/to/HoppyBrew/services/backend
PYTHONPATH=/path/to/HoppyBrew/services/backend TESTING=1 python3 seeds/seed_american_ipa.py
```

### For Production (PostgreSQL)

First, ensure the database container is running:

```bash
cd /path/to/HoppyBrew
docker compose up -d db
```

Wait for the database to be ready, then run:

```bash
cd /path/to/HoppyBrew/services/backend
PYTHONPATH=/path/to/HoppyBrew/services/backend python3 seeds/seed_american_ipa.py
```

Or run inside the Docker container, as a module from the default working
directory (`python seeds/seed_american_ipa.py` fails there with
`ModuleNotFoundError: No module named 'database'`, because only the `seeds/`
directory is on the import path):

```bash
docker compose exec app python -m seeds.seed_american_ipa
docker compose exec app python -m seeds.seed_yeast_strains
```

## Idempotent Behavior

The seed script is idempotent - running it multiple times will not create duplicate recipes. If the recipe already exists, it will return the existing recipe ID.

## Testing

Tests for the seed script are located in `tests/test_seeds/test_seed_american_ipa.py`.

Run the tests with:

```bash
cd /path/to/HoppyBrew/services/backend
python3 -m pytest tests/test_seeds/test_seed_american_ipa.py -v
```

## Usage Notes

This is a **base recipe** that can be used as a template for actual brewing sessions. When creating a brew batch from this recipe:

1. The recipe can be scaled up or down (e.g., 2x for 50L, 3x for 75L)
2. You can make alterations specific to each batch
3. Alterations might vary from brew to brew based on available ingredients or preferences
4. The recipe serves as a starting point for tracking your brewing process
