# HoppyBrew Wiki

Welcome to the HoppyBrew documentation for people who run it and people who work on it: architecture, APIs, database schema, development workflow, deployment and onboarding.

To install HoppyBrew, start with the [README quick start](../README.md#quick-start). It is the source of truth for installing; the pages here link back to it.

## Quick Links

- [Architecture](Architecture.md)
- [API Reference](API-Reference.md)
- [Database Schema](Database-Schema.md)
- [Frontend Component Guide](Frontend-Guide.md)
- [Development Guide](Development-Guide.md)
- [Deployment Guide](Deployment-Guide.md)
- [Operations Runbook](Operations-Runbook.md)
- [Troubleshooting](Troubleshooting.md)
- [User Onboarding](User-Onboarding.md)
- [Batch Timeline Visualization](Batch-Timeline.md)
- [Diagram Catalog](Diagram-Catalog.md)

## Platform Snapshot

| Layer | Technology | Notes |
| --- | --- | --- |
| UI | Nuxt 4 + shadcn-vue | Single-page app in `services/nuxt3-shadcn` with a composable-based data layer, built into the app image |
| API | FastAPI + Uvicorn | `services/backend` exposes resource-focused routers under `/api`; sign-in and roles (admin, brewer, viewer) on every route |
| Data | PostgreSQL + SQLAlchemy | Alembic migrations run on start; optional seeds under `services/backend/seeds` |
| Integrations | REST | iSpindel readings, Brewfather and BeerXML import, ntfy notifications, Home Assistant REST sensors (experimental) |
| Packaging | Docker Compose | One image, `ghcr.io/hoppybrew/hoppybrew`, plus PostgreSQL. `docker-compose.example.yml` runs the published image; `docker-compose.yml` builds from source |
| Automation | Makefile, Alembic, pytest, Playwright | Shared CLI entry points for backend/frontend workflows |

## Getting Started

**To run HoppyBrew**, follow the [README quick start](../README.md#quick-start):
download `docker-compose.example.yml` and `.env.example`, set `SECRET_KEY` and
`DATABASE_PASSWORD`, run `docker compose -f docker-compose.example.yml up -d`,
and sign in as `admin` with the password printed once in the container log
(`docker compose -f docker-compose.example.yml logs app`). The app is then at
<http://localhost:3010/> on the server. To look around with a made-up brewery,
set `HOPPYBREW_DEMO_DATA=true` before the first start. The
[Deployment Guide](Deployment-Guide.md) has the details.

**To work on the code**, see the [Development Guide](Development-Guide.md) and
[DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md):

```bash
git clone https://github.com/hoppybrew/hoppybrew.git
cd hoppybrew
cp .env.example .env    # then set SECRET_KEY and DATABASE_PASSWORD
docker compose up -d --build
```

## Documentation Map

| Page | What you will find |
| --- | --- |
| `Architecture.md` | System context, service boundaries, runtime/deployment diagrams, integration touch points |
| `API-Reference.md` | REST surface area grouped by tags, payload contracts, HomeAssistant integration patterns |
| `Database-Schema.md` | ERDs for ingredients, profiles, inventory plus normalization rules and migration strategy |
| `Frontend-Guide.md` | Nuxt 4 architecture, composable patterns, UI conventions, and quality gates |
| `Development-Guide.md` | Local environments, tooling, coding standards, and validation checklist |
| `Deployment-Guide.md` | Installing with Docker Compose, first sign-in, settings, backups and upgrades |
| `Operations-Runbook.md` | Health checks, logs, backups and upgrades for a running install |
| `Troubleshooting.md` | Common problems and their fixes |
| `User-Onboarding.md` | First steps in the app, roles, and a contributor's first day |
| `Diagram-Catalog.md` | Direct PNG/SVG embeds for every rendered PlantUML asset categorized by domain |

## Diagram Workflows

All original `.puml` sources live in `docs/diagrams/plantuml`. Rendered PNG/SVG variants are generated with:

```bash
scripts/render_plantuml_diagrams.py
```

Outputs are written to `wiki/diagrams`. See [Diagram Catalog](Diagram-Catalog.md) for the full gallery and regeneration instructions.

## Maintainers & Contributions

- See the [roadmap](../ROADMAP.md) for what is planned. Ideas go to [GitHub Discussions](https://github.com/hoppybrew/hoppybrew/discussions), bugs to the [issue tracker](https://github.com/hoppybrew/hoppybrew/issues).
- Follow the coding standards captured in `CONTRIBUTING.md` and `TESTING_STRATEGY.md`.
- Prefer documentation pull requests that update both the textual guidance and the relevant PlantUML diagram.
- When touching the database schema, add or update Alembic migrations plus ERD exports.

Please keep this wiki up to date when introducing structural changes—diagram updates, new endpoints, and deployment adjustments should all land here first.
