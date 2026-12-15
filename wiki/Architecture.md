# Architecture

HoppyBrew is intentionally small: one app container (a FastAPI backend that
also serves the built Nuxt 4 web app) and a PostgreSQL database. This page
describes how the parts fit together and where each responsibility lives.

## System Context

1. **Brewers, viewers and admins** use the web app in a browser, on a computer
   or a phone. Every API call is made as a signed-in user.
2. **Brewing devices** (iSpindel) post readings to `POST /api/ingest/ispindel`
   with a per-device token. The device must reach HoppyBrew over the local
   network; see [DEVICE_INGEST.md](../documents/features/DEVICE_INGEST.md).
3. **Home Assistant** (optional, experimental) reads batch status from the
   read-only `/api/homeassistant/*` endpoints with a user's token.
4. **ntfy** (optional) receives brew-day alarms and device warnings.
5. **A reverse proxy or tunnel** (optional) gives HTTPS access from other
   devices; see [Running HoppyBrew behind a reverse proxy](../docs/deployment/reverse-proxy.md).

## Logical View

![Component View](diagrams/architecture/ComponentDiagram-HoppuBrew.png)

| Component | Responsibilities | Implementation |
| --- | --- | --- |
| Client (Nuxt 4 + shadcn-vue) | Recipe editor, inventory, brew day, fermentation, calculators | `services/nuxt3-shadcn`, a single-page app with composables (`useRecipes`, `useBatches`, …) per [FRONTEND_ARCHITECTURE.md](../services/nuxt3-shadcn/FRONTEND_ARCHITECTURE.md) |
| API (FastAPI) | Validates payloads, enforces sign-in and roles, exposes resource routers grouped by tags | `services/backend/main.py` and `api/router.py` with per-domain submodules |
| Domain modules | Brewing calculations, imports (BeerXML, Brewfather), beer style refresh, device ingest, notifications | `services/backend/modules/*`, `api/endpoints/*`, `Database/Schemas/*` |
| Persistence | SQLAlchemy models, Alembic migrations, PostgreSQL | `services/backend/Database/Models`, `services/backend/migrations` |
| Observability | Logging, the admin-only `/api/logs`, the public `/health` probe, the container health check | `services/backend/logger_config.py`, `api/endpoints/health.py` |

## Runtime View

- **One port.** The image runs `uvicorn asgi:app`. `services/backend/asgi.py`
  sends `/api/**`, `/health` and the API docs paths to FastAPI and everything
  else to the generated web app, falling back to `index.html` so deep links
  work. The browser calls the relative `/api`, so the API is always
  same-origin.
- **Database container.** PostgreSQL 16, reached only over the Compose network;
  it publishes no host port. The engine is configured in
  `services/backend/database.py`.
- **Startup.** The app runs `alembic upgrade head`, makes sure the default
  source water profile exists, and creates the first admin account on an empty
  database. A failed migration stops the container instead of serving a
  half-migrated schema.

## Deployment Topology

1. GitHub holds the source and the CI workflows. A release publishes the image
   `ghcr.io/hoppybrew/hoppybrew` to the GitHub Container Registry, with SBOMs
   attached to the GitHub Release.
2. A host runs two containers, `app` and `db`, from
   `docker-compose.example.yml`. See the [Deployment Guide](Deployment-Guide.md).
3. Data lives in two volumes: `postgres_data` and `uploads`.

## Cross-cutting Concerns

- **Authentication and authorization.** Every API route needs a JWT, except a
  short list of public paths (sign-in, sign-out, the health probes, device
  ingest). The token comes as an `Authorization: Bearer` header or as the
  browser's `HttpOnly` session cookie; a write authenticated by the cookie
  must also carry the `X-HoppyBrew-CSRF` header. Each account is a `viewer`
  (reads the brewing data), a `brewer` (also changes it) or an `admin` (also
  manages users and reads the log). The `enforce_authentication` middleware in
  `main.py` checks the token, and router-level guards in `api/router.py` check
  the role. See [AUTHENTICATION.md](../documents/AUTHENTICATION.md).
- **API docs.** `/docs`, `/redoc` and `/openapi.json` need a sign-in by default
  (`API_DOCS=signed-in`); `public` opens them, `off` or `PRODUCTION=true`
  removes them.
- **Configuration.** `.env` drives the database connection, secrets and
  optional features; every setting is listed in [`.env.example`](../.env.example).
- **Rate limiting.** Per client address, with stricter limits on sign-in and
  device ingest, and throttling of failed sign-ins.
- **Diagrams.** `.puml` sources live in `docs/diagrams/plantuml` and are
  rendered with `scripts/render_plantuml_diagrams.py`. Several of them date
  from the original course project and show an older setup (separate
  containers, a dedicated device port); where they disagree with this page,
  this page is right.

## Plans

Planned work is in the [roadmap](../ROADMAP.md).
