# Development Guide

Complete guide for setting up a local development environment and contributing to HoppyBrew.

## Table of Contents

- [Quick Start](#quick-start)
- [How the app is served](#how-the-app-is-served)
- [Development Environment Setup](#development-environment-setup)
- [Project Structure](#project-structure)
- [Development Workflow](#development-workflow)
- [Testing](#testing)
- [Code Quality](#code-quality)
- [Database Management](#database-management)
- [Debugging](#debugging)
- [Troubleshooting](#troubleshooting)
- [Contributing Guidelines](#contributing-guidelines)

---

## Quick Start

Get a development environment running in under 10 minutes:

```bash
# 1. Clone repository
git clone https://github.com/hoppybrew/hoppybrew.git
cd hoppybrew

# 2. Create .env (at least SECRET_KEY and DATABASE_PASSWORD; see .env.example)

# 3. Start the app and its database
docker compose up -d --build

# 4. Run the frontend dev server for hot reload (optional, see below)
cd services/nuxt3-shadcn
yarn install
yarn dev
```

Access the application:
- Whole app, API included: http://localhost:3010/
- Health check: http://localhost:3010/health
- API docs: http://localhost:3010/docs (sign in to the app in the same browser
  first; `API_DOCS` in `.env.example` makes them public or turns them off)
- Frontend dev server, when running: http://localhost:3000

---

## How the app is served

HoppyBrew ships as **one app container plus Postgres** (#377). The Nuxt app is
`ssr: false`, so there is no need for a Node server in production: `nuxt
generate` produces a static SPA, and FastAPI serves it next to the API.

```
                 +------------------------------------+
  browser  --->  |  app container (one port, :8000)   |  --->  db container
                 |                                    |        (postgres:16)
                 |  /api/**, /health  -> FastAPI       |
                 |  everything else   -> built SPA     |
                 +------------------------------------+
```

- `services/backend/asgi.py` is the entrypoint the image runs
  (`uvicorn asgi:app`). It routes `/api/**`, `/health` and the docs paths to the
  FastAPI app and everything else to the generated SPA, falling back to
  `index.html` so client-side routes survive a deep link and a refresh.
- `main:app` is still the API on its own, and it is what the test suite drives.
- The browser calls the **relative** `/api`, so the API is always same-origin.
  There is no API URL to bake into the build and nothing to configure in the
  reverse proxy beyond forwarding one port.

**The development loop is two processes**, because the SPA has to be rebuilt on
every edit and `nuxt generate` is too slow for that:

```bash
# terminal 1 - the API, reloading on change
cd services/backend
uvicorn main:app --reload --port 8000

# terminal 2 - the Nuxt dev server on :3000, with hot module reload
cd services/nuxt3-shadcn
yarn dev
```

Open http://localhost:3000. The dev server serves the pages and forwards
`/api/**` to the API via `server/routes/api/[...].ts` (upstream:
`NUXT_PUBLIC_API_URL`, default `http://localhost:8000`), so the browser sees the
same same-origin `/api` it sees in production and no CORS setup is needed.

That Nitro route and `server/routes/health.get.ts` exist **only** for this dev
loop and for the legacy standalone frontend image; the generated SPA in the app
image contains no server code at all.

To develop against a remote API instead, set
`NUXT_PUBLIC_API_BASE_URL=https://host/api` for the frontend and add your dev
origin to that backend's `CORS_ORIGINS`.

---

## Development Environment Setup

### Prerequisites

**Required:**
- Docker & Docker Compose 20.10+
- Node.js 20.x or higher
- Yarn 1.22+ or higher
- Git 2.30+

**Recommended:**
- Python 3.11+ (for backend development)
- PostgreSQL 16+ (for local database)
- VS Code with recommended extensions

**VS Code Extensions:**
- Python (ms-python.python)
- Pylance (ms-python.vscode-pylance)
- Vue - Official (vue.volar)
- ESLint (dbaeumer.vscode-eslint)
- Prettier (esbenp.prettier-vscode)
- Docker (ms-azuretools.vscode-docker)

### Backend Setup (Local Development)

#### 1. Install Python Dependencies

```bash
cd services/backend

# Create virtual environment
python3 -m venv .venv

# Activate virtual environment
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

#### 2. Configure Environment

```bash
# Copy example environment file
cp .env.example .env

# Edit .env with your settings
# For local development with SQLite:
TESTING=1
TEST_DATABASE_URL=sqlite:///./hoppybrew_dev.db

# For local PostgreSQL:
TESTING=0
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=hoppybrew_db
DATABASE_USER=postgres
DATABASE_PASSWORD=postgres
```

#### 3. Initialize Database

```bash
# Run migrations
alembic upgrade head

# Optional: load the development sample dataset (adds rows, deletes nothing)
python seed_data.py
```

#### 4. Start Development Server

```bash
# With auto-reload
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# With specific log level
uvicorn main:app --reload --log-level debug
```

### Frontend Setup (Local Development)

#### 1. Install Node Dependencies

```bash
cd services/nuxt3-shadcn

# Install dependencies
yarn install
```

#### 2. Configure API Endpoint

Nothing to configure for the normal loop: `runtimeConfig.public.API_BASE_URL`
defaults to the relative `/api`, and the dev server proxies that to
`NUXT_PUBLIC_API_URL` (default `http://localhost:8000`).

Override either value only for a non-standard setup:

```bash
# API on a different port
NUXT_PUBLIC_API_URL=http://localhost:8001 yarn dev

# browser talks straight to a remote API (needs CORS_ORIGINS there)
NUXT_PUBLIC_API_BASE_URL=https://hoppybrew.example.com/api yarn dev
```

#### 3. Start Development Server

```bash
# Start with hot module replacement
yarn dev

# Start on specific port
yarn dev --port 3001

# Start and open browser
yarn dev --open
```

### Docker Development Setup

For full stack development with Docker:

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Restart a service
docker compose restart app

# Stop all services
docker-compose down
```

**Development with Live Reload:**

`docker-compose.yml` builds the production image, which contains the SPA as
static files - editing source does not change a running container. For the
hot-reload loop run the two processes from
[How the app is served](#how-the-app-is-served) instead, against the compose
database:

```bash
# Postgres only
docker compose up -d db
```

---

## Project Structure

```
HoppyBrew/
├── services/
│   ├── backend/                    # FastAPI backend
│   │   ├── api/                   # API endpoints
│   │   │   ├── endpoints/         # Route handlers
│   │   │   └── router.py          # Main router
│   │   ├── Database/              # Database layer
│   │   │   ├── Models/            # SQLAlchemy models
│   │   │   └── Schemas/           # Pydantic schemas
│   │   ├── modules/               # Business logic
│   │   ├── tests/                 # Backend tests
│   │   ├── main.py                # FastAPI application (the API)
│   │   ├── asgi.py                # API + built SPA on one port (shipped)
│   │   ├── database.py            # Database configuration
│   │   └── requirements.txt       # Python dependencies
│   │
│   └── nuxt3-shadcn/              # Nuxt 3 frontend
│       ├── components/            # Vue components
│       ├── composables/           # Composable functions
│       ├── pages/                 # Application pages
│       ├── layouts/               # Layout components
│       ├── assets/                # Static assets
│       ├── public/                # Public files
│       ├── tests/                 # Frontend tests
│       └── nuxt.config.ts         # Nuxt configuration
│
├── alembic/                       # Database migrations
├── documents/                     # Project documentation
│   ├── docs/                      # Technical docs
│   └── images/                    # Images and diagrams
├── wiki/                          # Wiki pages
├── .github/                       # GitHub workflows
├── docker-compose.yml             # Docker orchestration
├── .env.example                   # Environment template
├── makefile                       # Build commands
└── README.md                      # Project overview
```

---

## Development Workflow

### Making Changes

1. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes**
   - Backend: Edit files in `services/backend/`
   - Frontend: Edit files in `services/nuxt3-shadcn/`

3. **Test your changes**
   ```bash
   # Backend tests
   cd services/backend
   pytest -v
   
   # Frontend tests
   cd services/nuxt3-shadcn
   yarn test
   ```

4. **Lint and format**
   ```bash
   # Backend
   make backend-format
   make backend-lint
   
   # Frontend
   yarn lint
   yarn format
   ```

5. **Commit your changes**
   ```bash
   git add .
   git commit -m "feat: add your feature description"
   ```

6. **Push and create PR**
   ```bash
   git push origin feature/your-feature-name
   ```

### Commit Message Format

Follow conventional commits:

```
type(scope): subject

body (optional)

footer (optional)
```

**Types:**
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

**Examples:**
```
feat(api): add batch cloning endpoint
fix(ui): correct recipe form validation
docs: update API documentation
test(backend): add tests for calculator endpoints
```

---

## Testing

### Backend Testing

**Run all tests:**
```bash
cd services/backend
pytest
```

**Run specific test file:**
```bash
pytest tests/test_endpoints/test_recipes.py
```

**Run with coverage:**
```bash
pytest --cov=. --cov-report=html
```

**Run with verbose output:**
```bash
pytest -v -s
```

**Test Structure:**
```
services/backend/tests/
├── conftest.py                 # Test configuration
├── test_endpoints/             # API endpoint tests
│   ├── test_recipes.py
│   ├── test_batches.py
│   └── ...
├── test_modules/               # Module tests
│   ├── test_calculators.py
│   └── ...
└── test_database/              # Database tests
    └── test_models.py
```

**Writing Tests:**

```python
def test_create_recipe(client, db_session):
    """Test recipe creation endpoint."""
    # Arrange
    recipe_data = {
        "name": "Test IPA",
        "batch_size_l": 20,
        "efficiency": 72
    }
    
    # Act
    response = client.post("/recipes", json=recipe_data)
    
    # Assert
    assert response.status_code == 201
    assert response.json()["name"] == "Test IPA"
```

### Frontend Testing

**Run all tests:**
```bash
cd services/nuxt3-shadcn
yarn test
```

**Run in watch mode:**
```bash
yarn test:watch
```

**Run E2E tests:**
```bash
yarn test:e2e
```

**Test Structure:**
```
services/nuxt3-shadcn/tests/
├── unit/                      # Component tests
│   └── components/
├── integration/               # Integration tests
└── e2e/                       # End-to-end tests
    └── recipes.spec.ts
```

**Writing Component Tests:**

```typescript
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import RecipeCard from '@/components/RecipeCard.vue'

describe('RecipeCard', () => {
  it('renders recipe name', () => {
    const wrapper = mount(RecipeCard, {
      props: {
        recipe: {
          name: 'Test IPA',
          og: 1.052,
          fg: 1.012
        }
      }
    })
    
    expect(wrapper.text()).toContain('Test IPA')
  })
})
```

---

## Code Quality

### Backend Code Quality

**Linting (Flake8):**
```bash
cd services/backend
flake8 .
```

**Formatting (Black):**
```bash
# Check formatting
black --check .

# Apply formatting
black .
```

**Type Checking (mypy):**
```bash
mypy .
```

**Code Quality Configuration:**

`.flake8`:
```ini
[flake8]
max-line-length = 88
extend-ignore = E203, W503
exclude = .git,.venv,__pycache__,alembic
```

`pyproject.toml`:
```toml
[tool.black]
line-length = 88
target-version = ['py311']
```

### REST contract for new endpoints (#233)

- A create answers `201` with the created row:
  `@router.post("/things", response_model=..., status_code=201)`.
- A delete answers `204` with no body: `@router.delete("/things/{thing_id}",
  status_code=204)`, and the handler returns nothing.
- Resources are plural kebab-case with no trailing slash, and a resource uses
  one path-parameter name everywhere (`{thing_id}`, never `{id}` on one verb).
- Renaming a path: keep the old one for one release with
  `add_deprecated_aliases(router, old=..., new=...)` from
  `api/deprecated_paths.py`, and move every frontend caller, script and doc to
  the new one in the same PR. Check `homeassistant_config_example.yaml`, the
  device ingest routes and `scripts/` before renaming anything an outside
  client may call.

See `documents/API_DOCUMENTATION.md` ("Conventions") for the whole list.

### Endpoint concurrency: sync vs async handlers

The backend uses a **synchronous** SQLAlchemy `Session` (`database.get_db`), and
some endpoints make blocking network calls (`requests`, favicon/image fetches).
FastAPI runs a **sync** (`def`) route handler in a threadpool, but runs an
**async** (`async def`) handler directly on the event loop. Doing blocking work
(a DB query/commit or a `requests` call) inside an `async def` handler therefore
**blocks the whole event loop** — while it runs, *no other request is served*
(issue #230).

Follow this convention for new endpoints:

- **Default to `def` (not `async def`).** A plain `def` handler runs in the
  threadpool, which matches the sync `Session` and any `requests`/blocking call.
  This is the correct choice for the vast majority of endpoints.

  ```python
  @router.get("/things")
  def list_things(db: Session = Depends(get_db)):
      return db.query(Thing).all()
  ```

- **Use `async def` only when you must `await` something** — e.g. reading an
  upload with `await file.read()`, or awaiting a genuinely async client. In that
  case, do **not** perform sync DB or `requests` I/O directly in the handler.
  Push the blocking work into the threadpool:

  ```python
  from fastapi.concurrency import run_in_threadpool

  @router.post("/imports")
  async def import_things(file: UploadFile = File(...),
                          db: Session = Depends(get_db)):
      raw = await file.read()                 # must be async
      return await run_in_threadpool(_import_sync, raw, db)  # blocking work off the loop
  ```

- **Multi-fetch loops** (downloading many images/favicons in one request) must
  never run inline in an async handler. Run them in the threadpool (as above) or
  a `BackgroundTasks` job so the event loop stays free.

Rule of thumb: **if a handler is `async def`, grep its body — it must contain an
`await` and must not call the sync `db`/`requests` directly.** The I/O-free
probes in `api/endpoints/health.py` (`/health`, `/version`) intentionally stay
`async def` so they are always answered straight off the event loop.

### Frontend Code Quality

**Linting (ESLint):**
```bash
yarn lint
```

**Formatting (Prettier):**
```bash
# Check formatting
yarn format:check

# Apply formatting
yarn format
```

**Type Checking:**
```bash
yarn type-check
```

---

## Database Management

### Migrations

Alembic is the single source of truth for the schema (#219). The chain starts at
one baseline revision, `0040_baseline`, autogenerated from `Base.metadata`:

```
<base> -> 0040_baseline -> 0041_schema_bookkeeping -> 0042_seed_catalog
       -> 0043_inventory_numeric -> 0044_widen_profile_numerics
       -> 0045_fk_indexes -> 0046_batches_status_check
       -> 0047_profile_name_uniques -> 0048_batch_equip_set_null
       -> 0049_supplier_prod_uniqs -> 0050_substitute_fk_actions
       -> 0051_drop_user_password
       -> 0052_readings_timestamptz -> 0053_readings_device_id
       -> 0054_readings_source -> 0055_readings_raw
       -> 0056_readings_device_uniq -> 0057_devices_batch_id
       -> 0058_devices_last_seen -> 0059_device_assignments
       -> 0060_device_token_hash -> 0061_drop_device_tokens
```

`0043`-`0051` are the migration backlog #219 was blocking, shipped together as
release 4.

`0052`-`0061` are the shared device migration the whole Integrations area was
waiting on, shipped as release 5 with the iSpindel LAN ingest endpoint (see
`documents/features/DEVICE_INGEST.md`).

The 42 revisions that came before live in `migrations/versions_archive/`. They
are kept for history and are **outside** Alembic's search path, so Alembic does
not see them. They produced a database 124 structural differences away from the
one the models declare, which is why the chain was baselined rather than
repaired (#219).

**Create a new migration:**
```bash
cd services/backend
alembic revision --autogenerate -m "Add new field to recipes"
```

Five rules for a new revision. The first three are enforced by CI; the last two
are the ones that cost a release to learn.

1. **Keep the revision id to 32 characters or fewer.** `alembic_version.version_num`
   is `VARCHAR(32)` until `0041` widens it to 64, and a database created before
   that is still out there. A pytest assertion fails if you go over.
2. **One head.** `alembic heads` must print exactly one revision; a pytest
   assertion checks it. If you branched, add a merge revision.
3. **`alembic check` must be clean.** CI runs it against a freshly built
   PostgreSQL database, and it fails if the models and the chain disagree. So a
   model change and its migration belong in the same commit. If the check is
   red, generate the missing revision - do not adjust the check.
4. **If you change a column's type, change its Pydantic field too.**
   `alembic check` compares the models to the chain; nothing compares either to
   `Database/Schemas/`. Pydantic v2 does **not** coerce a number into a `str`
   (`string_type`) and refuses a fraction for an `int` (`int_from_float`), so a
   widened column behind a stale schema either 500s on read or 422s on write.
   Both happened in review on #219 T4; the SQLite suite cannot see it, because
   a PostgreSQL-only migration never runs there.
5. **Do not rewrite the user's rows.** A migration that cleans data should
   first ask whether it has anything to clean - measure on a restored dump -
   and should scope any `UPDATE` with a `WHERE` so a healthy database is left
   alone. If the data genuinely violates the new rule, fail with the offending
   values and let the person who created them decide; `0046` and `0047` are the
   pattern. Merging or renaming rows on the user's behalf is how #383 happened.

**Rolling a release back once it has applied DDL** is no longer just
"redeploy the previous image". The old image's chain cannot locate the new
revisions and refuses to start with `Can't locate revision identified by
'...'`. Downgrade **first**, with the new image still running, then switch the
image back. On PostgreSQL the whole `upgrade head` runs in one transaction, so
a migration that fails leaves the database untouched and needs no rollback of
its own.

**Apply migrations:**
```bash
# Upgrade to latest
alembic upgrade head

# Upgrade by one version
alembic upgrade +1

# Downgrade by one version
alembic downgrade -1
```

**View migration history:**
```bash
alembic history
alembic current
```

**If your dev database was built by the old chain.** It records
`0039_add_equipment_heat_profile`, which the baseline chain cannot locate, so you
will see `Can't locate revision identified by '0039_...'`. The fix is to rebuild
it from the baseline - drop the database and let `alembic upgrade head` create
it:

```bash
docker compose down -v        # or drop just the app database
docker compose up -d db
alembic upgrade head
```

Do **not** hand-stamp it to the new baseline. A database built by the old chain
really does have a different shape from what the models declare, and stamping it
would be claiming otherwise - exactly the bug #219 removed.

### What startup does to the schema

`modules/schema_manager.py::ensure_schema` runs once in the FastAPI lifespan.
On PostgreSQL it is three steps and **there is no fallback**:

1. `_refuse_unversioned_populated_db` - a database with application tables and
   no `alembic_version` is refused by name, with the remedy in the message.
   Nothing guesses which revision built it; guessing is what #219 undid.
2. `alembic upgrade head`, with no `try`/`except`.
3. `log_drift_if_any` - runs the same comparison as `alembic check`, logs
   `ERROR` with the operation list if it is not empty, and returns. It never
   writes DDL and never aborts: a cosmetic diff must not be able to take live
   down, and the hard gate is CI.

**A failed migration means the app does not start.** The exception propagates,
uvicorn exits, the container is unhealthy and the deploy is rolled back by
redeploying the previous image. That is deliberate (#219): the behaviour it
replaces was a silent `create_all` that let the app serve a schema nobody
declared, which is how the live schema came to be 124 structural differences
away from what the chain builds. An aborted start cannot lose data.

SQLite - the test suite and local dev - still uses `create_all`, and is
untouched by all of this. That is safe because `0040_baseline` was generated
from the same `Base.metadata` that `create_all` uses, and the two produce
byte-identical PostgreSQL schemas.

**The adoption step is gone (#219 T3).** Exactly one database in existence was
built by `create_all` while `alembic_version` claimed
`0029_recipe_stock_links`: the live one. `adopt_legacy_create_all_db` brought it
onto the baselined chain on 2026-10-21 by stamping `0040_baseline` after
verifying its schema, and it has been deleted along with its decision flag
`HOPPYBREW_SEED_CATALOG_ON_ADOPT` and the pinned post-baseline revision set it
was proven against. A startup branch that stamps a revision on a database it has
only inspected is a loaded gun with no remaining target, and
`tests/test_modules/test_schema_manager.py::test_the_band_aids_are_gone` asserts
it stays deleted.

What this means if you meet a create_all-managed HoppyBrew database now: startup
refuses it by name and tells you to either point the app at an empty database
and let the chain build it, or verify with `alembic check` and stamp it
deliberately by hand. There is no automatic path, on purpose.

The PostgreSQL startup paths are proven in
`tests/test_migrations/test_startup_postgres.py` (skipped unless
`TEST_POSTGRES_URL` is set; the `migrations` CI job sets it):

```bash
TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
    python -m pytest --no-cov tests/test_migrations/test_startup_postgres.py
```

### Seeding Data

All seed scripts live in `services/backend/seeds/` (see its `README.md`);
run them from `services/backend`. Water profiles and fermentation templates
come with the migrations, and beer and cider styles are loaded from the Styles
page (Refresh) or with `python -m tools.refresh_beer_styles`.

**Seed the development sample dataset** (recipes, batches, inventory):
```bash
python seed_data.py
```

**Seed specific data** (each can be run twice and deletes nothing):
```bash
python -m seeds.seed_american_ipa    # one example recipe
python -m seeds.seed_yeast_strains   # yeast strain library
python -m seeds.seed_references      # reference links
```

**Reset database:**
```bash
# Drop all tables
alembic downgrade base

# Recreate tables
alembic upgrade head

# Reseed data
python seed_data.py
```

### Database CLI

**Connect to PostgreSQL:**
```bash
# Local
psql -h localhost -U postgres -d hoppybrew_db

# Docker
docker exec -it hoppybrew-db-1 psql -U postgres -d hoppybrew_db
```

**Useful SQL queries:**
```sql
-- List all tables
\dt

-- Describe table
\d recipes

-- Count records
SELECT COUNT(*) FROM recipes;

-- View recent batches
SELECT * FROM batches ORDER BY created_at DESC LIMIT 10;
```

---

## Debugging

### Backend Debugging

**Python Debugger (pdb):**
```python
import pdb; pdb.set_trace()
```

**VS Code Launch Configuration:**

`.vscode/launch.json`:
```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Python: FastAPI",
      "type": "python",
      "request": "launch",
      "module": "uvicorn",
      "args": [
        "main:app",
        "--reload",
        "--host", "0.0.0.0",
        "--port", "8000"
      ],
      "jinja": true,
      "justMyCode": false,
      "cwd": "${workspaceFolder}/services/backend"
    }
  ]
}
```

**View Logs:**
```bash
# Backend logs
docker compose logs -f app

# Filter logs
docker compose logs app | grep ERROR
```

### Frontend Debugging

**Vue DevTools:**
- Install Vue DevTools browser extension
- Access at http://localhost:3000

**Browser Console:**
```javascript
// In any component
console.log('Debug:', this.recipeData)
```

**Nuxt DevTools:**
- Automatically enabled in development
- Press Shift+Option+D to toggle

---

## Troubleshooting

### Common Issues

#### Port Already in Use

**Error:** `Address already in use: 8000 or 3000`

**Solution:**
```bash
# Find process using port
lsof -i :8000
lsof -i :3000

# Kill process
kill -9 <PID>

# Or change port
uvicorn main:app --port 8001
yarn dev --port 3001
```

#### Database Connection Failed

**Error:** `Could not connect to database`

**Solution:**
```bash
# Check if PostgreSQL is running
docker-compose ps

# Restart database
docker-compose restart db

# Check logs
docker-compose logs db

# Verify connection
psql -h localhost -U postgres -d hoppybrew_db
```

#### Module Not Found

**Error:** `ModuleNotFoundError: No module named 'X'`

**Solution:**
```bash
# Backend
cd services/backend
pip install -r requirements.txt

# Frontend
cd services/nuxt3-shadcn
yarn install
```

#### Alembic Migration Failed

**Error:** `Target database is not up to date`

**Solution:**
```bash
# Check current version
alembic current

# Force to specific version
alembic stamp head

# Or reset and reapply
alembic downgrade base
alembic upgrade head
```

#### Frontend Build Fails

**Error:** `Error: Cannot find module '@/components/X'`

**Solution:**
```bash
# Clear Nuxt cache
rm -rf .nuxt
yarn dev

# Reinstall dependencies
rm -rf node_modules yarn.lock
yarn install
```

### Docker Issues

**Container won't start:**
```bash
# View container logs
docker logs hoppybrew-backend-1

# Check container status
docker ps -a

# Remove and recreate
docker-compose down
docker-compose up -d --build
```

**Volume permission issues:**
```bash
# Fix permissions
sudo chown -R $USER:$USER services/backend
```

---

## Contributing Guidelines

### Before You Start

1. Read [CONTRIBUTING.md](CONTRIBUTING.md)
2. Check [open issues](https://github.com/hoppybrew/hoppybrew/issues)
3. Review [ROADMAP.md](ROADMAP.md) for project direction

### Pull Request Checklist

- [ ] Code follows project style guidelines
- [ ] All tests pass
- [ ] New tests added for new features
- [ ] Documentation updated
- [ ] Commit messages follow convention
- [ ] No merge conflicts with main
- [ ] PR description explains changes

### Code Review Process

1. Automated checks run (linting, tests)
2. Maintainer reviews code
3. Address feedback
4. Approval and merge

---

## Additional Resources

- 📚 [Wiki](wiki/Home.md) - Comprehensive documentation
- 🏗️ [Architecture](wiki/Architecture.md) - System design
- 📖 [API Docs](documents/API_DOCUMENTATION.md) - API reference
- 🐛 [Issue Tracker](https://github.com/hoppybrew/hoppybrew/issues)
- 💬 [Discussions](https://github.com/hoppybrew/hoppybrew/discussions)

---

## Getting Help

**Stuck? Need help?**

1. Check this guide first
2. Search [existing issues](https://github.com/hoppybrew/hoppybrew/issues)
3. Ask in [Discussions](https://github.com/hoppybrew/hoppybrew/discussions)
4. Open a [new issue](https://github.com/hoppybrew/hoppybrew/issues/new)

**Response Times:**
- Critical bugs: 1-2 days
- Feature requests: 1-2 weeks
- Questions: 2-3 days

---

**Last Updated:** 2025-01-15  
**Guide Version:** 1.0.0
