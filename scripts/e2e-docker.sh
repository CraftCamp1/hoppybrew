#!/usr/bin/env bash
# =============================================================================
# Run the Playwright e2e suite against a throwaway app, entirely in Docker
# =============================================================================
# For a machine where a browser cannot start natively (a server without the
# libraries Chromium needs), or where nothing should be installed. CI does not
# use this: the "Frontend E2E" job starts the backend itself (see
# services/nuxt3-shadcn/playwright.config.ts).
#
#   scripts/e2e-docker.sh                       # the whole suite, chromium
#   scripts/e2e-docker.sh specs/batch-workflow  # one spec
#   scripts/e2e-docker.sh --repeat-each=3       # any `playwright test` argument
#
# What it starts, and removes again on exit, pass or fail:
#
#   hb-e2e-<id>-db   postgres:16-alpine, empty, random password
#   hb-e2e-<id>-app  the app image, built from this checkout (or E2E_IMAGE)
#   hb-e2e-<id>-pw   the Playwright image matching the installed version
#
# No port is published. The app and the browser share the database container's
# network namespace, so the app is http://localhost:8000 to the browser and
# invisible to everything else: two runs cannot collide and nothing on the host
# can be reached by mistake.
#
# Needs `yarn install` to have run in services/nuxt3-shadcn (the tests and the
# Playwright package are mounted from there, not installed in the container).
#
# Knobs, all optional:
#   E2E_IMAGE   use this app image instead of building one (it is not removed)
#   E2E_ID      the <id> in the names above (default: time and pid)
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND="$ROOT/services/nuxt3-shadcn"
ID="${E2E_ID:-$(date +%s)-$$}"
DB_NAME="hb-e2e-$ID-db"
APP_NAME="hb-e2e-$ID-app"
PW_NAME="hb-e2e-$ID-pw"
BUILT_IMAGE=""
IMAGE="${E2E_IMAGE:-}"

DB_PASSWORD="e2e-db-$ID"
ADMIN_USERNAME="e2e-admin"
ADMIN_PASSWORD="e2e-admin-$ID"
# A reserved domain, as in playwright.config.ts: /auth/me once answered 500
# for one (#568), and every spec signs in as this account.
ADMIN_EMAIL="e2e-admin@hoppybrew.local"
# Throwaway, and long enough for the backend's fail-fast check (>= 32 chars).
SECRET_KEY="e2e-only-not-a-real-secret-key-$ID-0123456789"

PW_PACKAGE="$FRONTEND/node_modules/@playwright/test/package.json"
if [ ! -f "$PW_PACKAGE" ]; then
    echo "FAIL: $PW_PACKAGE is missing. Run 'yarn install --frozen-lockfile' in $FRONTEND first."
    exit 1
fi
# The image has to carry the browsers of exactly the installed version.
PW_VERSION="$(sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p' "$PW_PACKAGE" | head -1)"
PW_IMAGE="mcr.microsoft.com/playwright:v$PW_VERSION-noble"

cleanup() {
    docker rm -f "$PW_NAME" "$APP_NAME" "$DB_NAME" >/dev/null 2>&1 || true
    if [ -n "$BUILT_IMAGE" ]; then
        docker rmi "$BUILT_IMAGE" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

if [ -z "$IMAGE" ]; then
    IMAGE="hb-e2e-$ID:latest"
    echo "== building $IMAGE from $ROOT"
    docker build -q -t "$IMAGE" "$ROOT" >/dev/null
    BUILT_IMAGE="$IMAGE"
fi

echo "== starting Postgres ($DB_NAME)"
docker run -d --name "$DB_NAME" \
    -e POSTGRES_PASSWORD="$DB_PASSWORD" \
    -e POSTGRES_DB=hoppybrew_db \
    postgres:16-alpine >/dev/null
# Over TCP on purpose: while the image initialises its data directory it runs a
# temporary server on the Unix socket only (see scripts/smoke-app-image.sh).
for _ in $(seq 1 60); do
    if docker exec "$DB_NAME" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; then break; fi
    sleep 1
done

echo "== starting $IMAGE ($APP_NAME)"
docker run -d --name "$APP_NAME" --network "container:$DB_NAME" \
    -e SECRET_KEY="$SECRET_KEY" \
    -e DATABASE_HOST=localhost \
    -e DATABASE_PASSWORD="$DB_PASSWORD" \
    -e DATABASE_NAME=hoppybrew_db \
    -e AUTH_ENABLED=true \
    -e RATE_LIMIT_ENABLED=false \
    -e LOGIN_THROTTLE_ENABLED=false \
    -e HOPPYBREW_ADMIN_USERNAME="$ADMIN_USERNAME" \
    -e HOPPYBREW_ADMIN_PASSWORD="$ADMIN_PASSWORD" \
    -e HOPPYBREW_ADMIN_EMAIL="$ADMIN_EMAIL" \
    "$IMAGE" >/dev/null
for _ in $(seq 1 90); do
    if docker exec "$APP_NAME" curl -fs http://localhost:8000/health >/dev/null 2>&1; then break; fi
    sleep 1
done
if ! docker exec "$APP_NAME" curl -fs http://localhost:8000/health >/dev/null 2>&1; then
    echo "FAIL: the app never became healthy. Logs:"
    docker logs "$APP_NAME" 2>&1 | tail -40
    exit 1
fi

echo "== running the suite in $PW_IMAGE"
# --ipc=host: Chromium runs out of shared memory in a default container.
# The user is the caller's, so the report and traces it writes into the
# checkout are not owned by root.
docker run --rm --name "$PW_NAME" --network "container:$DB_NAME" --ipc=host \
    --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -e CI="${CI:-}" \
    -e PLAYWRIGHT_BASE_URL=http://localhost:8000 \
    -e E2E_USERNAME="$ADMIN_USERNAME" \
    -e E2E_PASSWORD="$ADMIN_PASSWORD" \
    -v "$FRONTEND":/work -w /work \
    "$PW_IMAGE" \
    ./node_modules/.bin/playwright test --project=chromium "$@"
