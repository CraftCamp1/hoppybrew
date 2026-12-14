# HoppyBrew Copilot Instructions

- **Start Here**: Skim [README.md](../README.md) for product context and [AGENTS.md](../AGENTS.md) for coordination rules (update ROADMAP/status notes when plans change).
- **Architecture**: Nuxt 3 + shadcn-vue frontend hits FastAPI backend over REST; PostgreSQL primary store; Docker Compose default ports 3000/8000. See [Architecture Overview](../README.md#architecture-overview).
- **Key Paths**: Backend in [services/backend](../services/backend); frontend in [services/nuxt3-shadcn](../services/nuxt3-shadcn); migrations in [alembic](../alembic); docs in [documents](../documents).
- **Backend Patterns**: Routes under [services/backend/api/endpoints](../services/backend/api/endpoints) with business logic in [services/backend/modules](../services/backend/modules); Pydantic schemas live in Database/Schemas; config via `.env` templates; entrypoint [services/backend/main.py](../services/backend/main.py) wires FastAPI and DB.
- **DB & Migrations**: Use Alembic (`alembic revision --autogenerate -m "msg"`; `alembic upgrade head`). Seed helpers in [services/backend/seeds](../services/backend/seeds) (run as modules from `services/backend`, e.g. `python -m seeds.seed_american_ipa`); the development sample dataset is `python seed_data.py`.
- **Backend Run**: `cd services/backend && uvicorn main:app --reload --host 0.0.0.0 --port 8000`; with Compose use `docker-compose up -d` from repo root.
- **Backend Quality**: Format with `black .`, lint via `flake8 .`, type-check with `mypy .`; make targets: `make backend-format`, `make backend-lint`, `make backend-test`.
- **Frontend Patterns**: Nuxt composables drive data; shadcn-vue components; runtime API base set in `nuxt.config.ts` `runtimeConfig.public.apiBase`. Avoid hardcoded URLs.
- **API Calls**: Always use composables from [documents/API_BEST_PRACTICES.md](../documents/API_BEST_PRACTICES.md): `useApiConfig` for URL building/health, `useApi` for CRUD with error/loading refs, domain helpers like `useRecipes`/`useBatches`/`useInventory`. Never embed `http://localhost:8000` directly.
- **Frontend Run**: `cd services/nuxt3-shadcn && yarn install && yarn dev` (or `yarn dev --port 3001`). Build with `yarn build`; lint with `yarn lint`; format via `yarn format`; type-check `yarn type-check`.
- **Testing**: Backend: `cd services/backend && pytest` (coverage `pytest --cov`). Frontend: `cd services/nuxt3-shadcn && yarn test` or `yarn test:watch`; e2e `yarn test:e2e`. Known issue: SQLite test DB can be read-only in Docker—switch to local Postgres or fix volume permissions (see [TESTING_STRATEGY.md](../TESTING_STRATEGY.md)).
- **Make Targets**: `make docker-up/down/restart/logs` for stack control; `frontend-dev` runs Nuxt dev; `docker-build` rebuilds images.
- **Commits/PRs**: Use conventional commits (`feat`, `fix`, etc.) per [DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md#commit-message-format); ensure tests/lints pass and docs updated.
- **Debugging**: Backend logs via `docker-compose logs -f backend`; VS Code launch config in [DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md#debugging) for uvicorn; API health at `/health`.
- **Integration**: HomeAssistant REST sensors expect backend endpoints (see [API_DOCUMENTATION.md](../API_DOCUMENTATION.md)); respect REST schemas when modifying endpoints.
- **Docs to Consult**: Frontend API usage rules in [documents/API_BEST_PRACTICES.md](../documents/API_BEST_PRACTICES.md); troubleshooting and workflows in [DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md) and [TESTING_STRATEGY.md](../TESTING_STRATEGY.md).
