# HoppyBrew developer entry points.
#
# Backend Python deps live in services/backend/requirements.txt, the only
# Python manifest in the repo (the legacy root one was removed 9 Dec 2026:
# the tools/ scripts it was kept for use only the standard library). The
# frontend uses yarn (services/nuxt3-shadcn). Docker Compose v2 is invoked as
# `docker compose`, matching the v2 compose files in this repo.

.PHONY: help install test test-backend test-frontend lint format \
        docker-build docker-up docker-down docker-restart docker-logs docker-clean \
        backend-test backend-lint backend-format \
        frontend-install frontend-dev frontend-build frontend-lint \
        db-migrate db-upgrade db-downgrade

help:
	@echo "HoppyBrew make targets:"
	@echo ""
	@echo "Top level:"
	@echo "  install          - Install backend requirements + frontend deps"
	@echo "  test             - Backend (Docker) + frontend suites, as CI runs them"
	@echo "  test-backend     - flake8 + pytest in python:3.12-slim on a copy of the repo"
	@echo "  test-frontend    - yarn install --frozen-lockfile + vitest"
	@echo "  lint             - flake8 (Docker) + eslint ratchet (no new problems)"
	@echo "  format           - Format backend code (alias: backend-format)"
	@echo ""
	@echo "Docker (compose v2):"
	@echo "  docker-build     - Build containers"
	@echo "  docker-up        - Start containers (detached)"
	@echo "  docker-down      - Stop containers"
	@echo "  docker-restart   - Restart containers"
	@echo "  docker-logs      - Follow container logs"
	@echo "  docker-clean     - Stop containers and remove volumes"
	@echo ""
	@echo "Backend:"
	@echo "  backend-test     - cd services/backend && pytest"
	@echo "  backend-lint     - cd services/backend && flake8 ."
	@echo "  backend-format   - cd services/backend && black ."
	@echo ""
	@echo "Frontend (yarn):"
	@echo "  frontend-install - Install frontend dependencies"
	@echo "  frontend-dev     - Run frontend in development mode"
	@echo "  frontend-build   - Build frontend"
	@echo "  frontend-lint    - Full eslint (fails on the existing backlog)"
	@echo ""
	@echo "Database migrations (Alembic):"
	@echo "  db-migrate       - Create a migration (use msg='description')"
	@echo "  db-upgrade       - Upgrade to the latest migration"
	@echo "  db-downgrade     - Downgrade by one migration"

# --- Top-level convenience targets (delegate to the service-scoped ones) ---

install: frontend-install
	@echo "[Info] - Installing backend requirements (services/backend/requirements.txt)"
	pip3 install -r services/backend/requirements.txt
	@echo "Done"

# --- CI parity: the same commands PR Validation runs, no local venv needed ---
#
# The backend suite runs in a throwaway python:3.12-slim container (the version
# PR Validation and the image use) on a copy of the WHOLE repo: test_version
# reads the root VERSION and test_frontend_api_contract reads the frontend
# sources, so copying only services/backend fails both. node_modules, build
# output and git metadata are left out of the copy. pip downloads are cached
# in the hoppybrew-pip-cache volume.
#
# The frontend suite runs on the host after `yarn install --frozen-lockfile`
# (as CI does); a node_modules older than the lockfile is the usual reason a
# test passes in CI and fails here (2026-12: missing @iconify-json/* packages).

PY_IMAGE ?= python:3.12-slim
TEST_COPY_EXCLUDES = --exclude=./.git --exclude=node_modules --exclude=.nuxt --exclude=.output --exclude=./.claude

test: test-backend test-frontend

test-backend:
	@echo "[Info] - Backend: flake8 + pytest in $(PY_IMAGE), as PR Validation"
	docker run --rm -v "$(CURDIR)":/src:ro -v hoppybrew-pip-cache:/root/.cache/pip \
	  -e TESTING=1 -e TEST_DATABASE_URL=sqlite:///./tmp_test.db -e PYTHONPATH=/repo/services/backend \
	  $(PY_IMAGE) sh -ec 'mkdir /repo; cd /src; tar $(TEST_COPY_EXCLUDES) -cf - . | tar -xf - -C /repo; \
	    cd /repo/services/backend; pip install -q -r requirements.txt; \
	    python -m flake8 .; \
	    python -m pytest -q --cov=. --cov-report=term-missing --cov-fail-under=70'

test-frontend:
	@echo "[Info] - Frontend: frozen install + vitest, as PR Validation"
	cd services/nuxt3-shadcn && yarn install --frozen-lockfile && yarn run test:unit

# The frontend half is the ESLint ratchet PR Validation runs (#247): it fails
# only when there are more problems than services/nuxt3-shadcn/eslint-baseline.json
# allows. `make frontend-lint` is the full `yarn lint`, which still fails on
# the existing backlog.
lint:
	@echo "[Info] - Lint: flake8 in $(PY_IMAGE) + eslint ratchet"
	docker run --rm -v "$(CURDIR)/services/backend":/src:ro -v hoppybrew-pip-cache:/root/.cache/pip \
	  $(PY_IMAGE) sh -ec 'cd /src; pip install -q -r requirements.txt; python -m flake8 .'
	cd services/nuxt3-shadcn && yarn run lint:ratchet

format: backend-format

# --- Docker (compose v2) ---

docker-build:
	@echo "[Info] - Building Docker containers"
	docker compose build
	@echo "Done"

docker-up:
	@echo "[Info] - Starting Docker containers"
	docker compose up -d
	@echo "Done"

docker-down:
	@echo "[Info] - Stopping Docker containers"
	docker compose down
	@echo "Done"

docker-restart:
	@echo "[Info] - Restarting Docker containers"
	docker compose restart
	@echo "Done"

docker-logs:
	@echo "[Info] - Showing Docker logs"
	docker compose logs -f

docker-clean:
	@echo "[Info] - Removing Docker containers, networks, and volumes"
	docker compose down -v
	@echo "Done"

# --- Backend ---

backend-test:
	@echo "[Info] - Running backend tests"
	cd services/backend && python -m pytest
	@echo "Done"

backend-lint:
	@echo "[Info] - Linting backend code"
	cd services/backend && python -m flake8 .
	@echo "Done"

backend-format:
	@echo "[Info] - Formatting backend code"
	cd services/backend && python -m black .
	@echo "Done"

# --- Frontend (yarn) ---

frontend-install:
	@echo "[Info] - Installing frontend dependencies"
	cd services/nuxt3-shadcn && yarn install
	@echo "Done"

frontend-dev:
	@echo "[Info] - Running frontend in development mode"
	cd services/nuxt3-shadcn && yarn dev

frontend-build:
	@echo "[Info] - Building frontend"
	cd services/nuxt3-shadcn && yarn build
	@echo "Done"

frontend-lint:
	@echo "[Info] - Linting frontend code"
	cd services/nuxt3-shadcn && yarn lint
	@echo "Done"

# --- Database migrations (Alembic) ---

db-migrate:
	@echo "[Info] - Creating new database migration"
	cd services/backend && alembic revision --autogenerate -m "$(msg)"
	@echo "Done"

db-upgrade:
	@echo "[Info] - Upgrading database to latest migration"
	cd services/backend && alembic upgrade head
	@echo "Done"

db-downgrade:
	@echo "[Info] - Downgrading database by one migration"
	cd services/backend && alembic downgrade -1
	@echo "Done"

