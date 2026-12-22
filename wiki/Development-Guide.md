# Development Guide

This guide documents the repeatable workflow for contributing to HoppyBrew across backend and frontend codebases. [DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md) in the repository has the full version.

## Prerequisites

| Tool | Version | Notes |
| --- | --- | --- |
| Python | 3.11+ | Backend (FastAPI, Alembic, pytest) |
| Node.js | 20+ and Yarn 1.22+ | Nuxt 4 frontend |
| Docker with Docker Compose | recent | Runs the app and PostgreSQL |
| Java | 11+ | PlantUML rendering via `tools/plantuml` (downloads a pinned jar on first use) |

Clone the repository and copy the environment template:

```bash
git clone https://github.com/hoppybrew/hoppybrew.git
cd hoppybrew
cp .env.example .env    # then set SECRET_KEY and DATABASE_PASSWORD
```

## Backend Workflow (`services/backend`)

```bash
cd services/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Key commands:

| Action | Command |
| --- | --- |
| Run API locally | `uvicorn main:app --reload --port 8000` |
| Run unit tests | `pytest` or `make backend-test` |
| Format/lint | `black .`, `flake8 .`, or `make backend-format` |
| Generate migration | `alembic revision --autogenerate -m "describe change"` |
| Apply migrations | `alembic upgrade head` or `make db-upgrade` |
| Seed data | `python seed_data.py` (dev sample dataset), `python -m seeds demo` (the demo brewery), `python -m seeds.<script>` (see `seeds/README.md`) |

Keep schemas (`Database/Schemas`) and models (`Database/Models`) aligned whenever fields change.

## Frontend Workflow (`services/nuxt3-shadcn`)

```bash
cd services/nuxt3-shadcn
yarn install
yarn dev --open
```

Commands:

| Action | Command |
| --- | --- |
| Development server | `yarn dev` (http://localhost:3000; forwards `/api` to the API on :8000) |
| Unit tests | `yarn test:unit` |
| E2E tests | `yarn test:e2e` (Playwright) |
| Build | `yarn build && yarn preview` |
| Lint | `yarn lint` |

Composables (`composables/`) are the only place that should make HTTP calls. Ensure new routes have matching composables and Vitest coverage.

## Full-stack via Docker Compose

```bash
docker compose up -d --build
```

`docker-compose.yml` builds the same image that is published: one `app`
container serving the API and the built web app, and a `db` container.

- Whole app, API included: http://localhost:3010/
- Health check: http://localhost:3010/health
- API docs: http://localhost:3010/docs (sign in to the app in the same browser
  first, or set `API_DOCS=public` in `.env`)
- The database publishes no host port; use `docker compose exec db psql -U postgres hoppybrew_db`.

On the first start the app creates an `admin` account and prints its password
once: `docker compose logs app`. Use `docker compose logs -f app` while
debugging and `docker compose down -v` for a clean slate (this deletes the
database).

The image contains the built web app, so editing source does not change a
running container. For hot reload, run `docker compose up -d db`, then the API
(`uvicorn main:app --reload --port 8000` in `services/backend`) and the Nuxt
dev server (`yarn dev` in `services/nuxt3-shadcn`) as two processes, and open
http://localhost:3000. See
[DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md#how-the-app-is-served).

## Data Seeding

The migrations bring the water profiles, the fermentation templates and, on a
new database, a starter ingredient library. Beer and cider styles are loaded
from the **Styles** page. Optional extras:

```bash
cd services/backend
python -m seeds demo                 # the demo brewery (python -m seeds demo --remove takes it out)
python -m seeds.seed_american_ipa    # one example recipe
python -m seeds.seed_yeast_strains   # commercial yeast strains
python -m seeds.seed_references      # links to brewing sites
```

In the container, prefix them with `docker compose exec app`.

## PlantUML Pipeline

All diagrams live in `docs/diagrams/plantuml`. Render the PNG/SVG catalog whenever diagrams change:

```bash
scripts/render_plantuml_diagrams.py
```

- Outputs land in `wiki/diagrams` for GitHub publishing. The PlantUML jar is not committed: `tools/plantuml` downloads a pinned, checksum-verified copy on first use (needs Java 11+).
- Four aggregate ERDs (`ERD.puml`, `Inventory.puml`, `Recipie.puml`, `Fermentable.puml`) currently require manual cleanup due to nested `@startuml` blocks.

## Quality Gates

1. **Static analysis** – `make backend-lint`, `yarn lint`, Tailwind conventions.
2. **Unit tests** – `pytest`, `vitest`.
3. **E2E** – `yarn test:e2e` (Playwright).
4. **Formatting** – `black`, `isort`, Prettier, ESLint autofix.
5. **Docs** – Update this wiki + diagrams for any architecture/API change. Include reproduction steps when fixing production bugs.

## Useful Shortcuts

| Goal | Command |
| --- | --- |
| Rebuild everything | `docker compose up -d --build` |
| Run backend + frontend dev servers concurrently | Two terminals, or `tmux`/`zellij` |
| Tail logs | `docker compose logs -f app`, or the admin-only log page in the app |

## Troubleshooting

- **Port conflicts** – free ports 3000, 3010 and 8000, or change them (the `ports:` line in `docker-compose.yml`, `yarn dev --port`, `uvicorn --port`).
- **Migrations failing** – ensure Postgres is healthy (`docker compose ps`, `pg_isready`). Delete volumes (`docker compose down -v`) only if you can afford data loss.
- **Node dependencies** – remove `node_modules` + `.nuxt`, then re-run `yarn install`.
- **Playwright** – run `npx playwright install --with-deps` inside `services/nuxt3-shadcn` if browsers are missing.

Document any additional edge cases directly in this page.
