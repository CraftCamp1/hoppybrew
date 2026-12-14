#!/usr/bin/env bash
# =============================================================================
# Smoke test for the one-app image (#377)
# =============================================================================
# Runs the built image against a throwaway Postgres and checks the routing
# contract that the single container has to honour: the SPA on page routes, the
# API under /api, a JSON (never HTML) answer for a bad API path, and a login
# that works. Unit tests cover the wrapper in isolation
# (services/backend/tests/test_single_port_app.py); this checks the thing we
# actually ship - built assets, non-root user, uploads path and all.
#
#   docker build -t hoppybrew:local .
#   scripts/smoke-app-image.sh hoppybrew:local
#
# Containers are named hb-test-smoke-* and are removed on exit, pass or fail.
#
# Starting the two containers is retried, because a `docker run` that fails on
# a busy runner says nothing about the image under test (#396). Knobs, all
# optional: SMOKE_NAME_PREFIX (container name prefix, for two runs on one
# host), SMOKE_START_ATTEMPTS (3), SMOKE_RETRY_DELAY (5 s), SMOKE_DB_WAIT (60 s
# per attempt for Postgres to accept connections).
# =============================================================================
set -euo pipefail

IMAGE="${1:-hoppybrew:local}"
NAME_PREFIX="${SMOKE_NAME_PREFIX:-hb-test-smoke}"
DB_NAME="$NAME_PREFIX-db"
APP_NAME="$NAME_PREFIX-app"
START_ATTEMPTS="${SMOKE_START_ATTEMPTS:-3}"
RETRY_DELAY="${SMOKE_RETRY_DELAY:-5}"
DB_WAIT="${SMOKE_DB_WAIT:-60}"
DB_PASSWORD="smoke-$(date +%s)-$$"
ADMIN_PASSWORD="smoke-admin-$(date +%s)-$$"
# Throwaway, and long enough for the backend's fail-fast check (>= 32 chars).
SECRET_KEY="smoke-only-not-a-real-secret-key-$(date +%s)"

failures=0

cleanup() {
    docker rm -f "$APP_NAME" "$DB_NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
cleanup

# -----------------------------------------------------------------------------
# Starting containers (#396). A bare `docker run -d` under `set -e` used to end
# the whole run with nothing but "exit code 1" when the daemon hiccuped, before
# a single check had looked at the image. Each start is now tried a few times,
# and a start that fails says what the container looked like.
# -----------------------------------------------------------------------------

# What a container that did not come up looks like. Never fails the run itself.
diagnose() {
    local name="$1"
    echo "--- docker ps -a for $name"
    docker ps -a --filter "name=$name" \
        --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}' 2>&1 || true
    echo "--- docker logs $name (last 40 lines)"
    docker logs "$name" 2>&1 | tail -40 || true
    echo "---"
}

# One `docker run -d`. On failure: report, and remove the half-made container
# so the next attempt can reuse the name.
run_detached() {
    local name="$1"
    shift
    if docker run -d --name "$name" "$@" >/dev/null; then
        return 0
    fi
    echo "WARN: 'docker run' did not start $name"
    diagnose "$name"
    docker rm -f "$name" >/dev/null 2>&1 || true
    return 1
}

# Run a command up to $START_ATTEMPTS times, pausing between failures.
retry() {
    local attempt
    for attempt in $(seq 1 "$START_ATTEMPTS"); do
        if "$@"; then
            return 0
        fi
        echo "WARN: attempt $attempt of $START_ATTEMPTS failed"
        if [ "$attempt" -lt "$START_ATTEMPTS" ]; then
            sleep "$RETRY_DELAY"
        fi
    done
    return 1
}

# Over TCP on purpose: while the image initialises its data directory it runs a
# temporary server on the Unix socket only, and "ready" there is followed by a
# restart. The server the app will talk to is the one listening on 127.0.0.1.
db_ready() { docker exec "$DB_NAME" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; }
db_running() { [ "$(docker inspect -f '{{.State.Running}}' "$DB_NAME" 2>/dev/null)" = "true" ]; }

# Start Postgres and wait, at most $DB_WAIT seconds, until it accepts
# connections. A container that has exited is not waited for.
start_postgres() {
    run_detached "$DB_NAME" \
        -e POSTGRES_PASSWORD="$DB_PASSWORD" \
        -e POSTGRES_DB=hoppybrew_db \
        postgres:16-alpine || return 1
    local reason="was not accepting connections after ${DB_WAIT}s"
    for _ in $(seq 1 "$DB_WAIT"); do
        if db_ready; then
            return 0
        fi
        if ! db_running; then
            reason="exited before it was ready"
            break
        fi
        sleep 1
    done
    echo "WARN: Postgres ($DB_NAME) $reason"
    diagnose "$DB_NAME"
    docker rm -f "$DB_NAME" >/dev/null 2>&1 || true
    return 1
}

# Shares the database container's network namespace, so no new Docker network
# is created and Postgres is simply on localhost.
start_app() {
    run_detached "$APP_NAME" --network "container:$DB_NAME" \
        -e SECRET_KEY="$SECRET_KEY" \
        -e DATABASE_HOST=localhost \
        -e DATABASE_PASSWORD="$DB_PASSWORD" \
        -e DATABASE_NAME=hoppybrew_db \
        -e AUTH_ENABLED=true \
        -e RATE_LIMIT_ENABLED=false \
        -e HOPPYBREW_ADMIN_USERNAME=smoke-admin \
        -e HOPPYBREW_ADMIN_PASSWORD="$ADMIN_PASSWORD" \
        -e HOPPYBREW_DEMO_DATA=true \
        "$IMAGE"
}

echo "== starting Postgres"
if ! retry start_postgres; then
    echo "FAIL: the throwaway Postgres did not come up in $START_ATTEMPTS attempts."
    echo "      No check has run: this is the runner or the daemon, not $IMAGE."
    exit 1
fi

echo "== starting $IMAGE"
if ! retry start_app; then
    echo "FAIL: could not start a container from $IMAGE in $START_ATTEMPTS attempts."
    echo "      No check has run."
    exit 1
fi

in_app() { docker exec "$APP_NAME" "$@"; }

for _ in $(seq 1 60); do
    if in_app curl -fs http://localhost:8000/health >/dev/null 2>&1; then break; fi
    sleep 1
done
if ! in_app curl -fs http://localhost:8000/health >/dev/null 2>&1; then
    echo "FAIL: the app never became healthy. Logs:"
    docker logs "$APP_NAME" 2>&1 | tail -40
    exit 1
fi

# -----------------------------------------------------------------------------
# Helpers. Each check prints one line and never aborts the run, so a failing
# image reports every problem it has instead of only the first.
# -----------------------------------------------------------------------------
check() {
    local label="$1" expected="$2" actual="$3"
    if [ "$actual" = "$expected" ]; then
        echo "ok   $label"
    else
        echo "FAIL $label: expected '$expected', got '$actual'"
        failures=$((failures + 1))
    fi
}

check_contains() {
    local label="$1" needle="$2" haystack="$3"
    case "$haystack" in
        *"$needle"*) echo "ok   $label" ;;
        *) echo "FAIL $label: '$needle' not found in: $(printf '%s' "$haystack" | head -c 200)"
           failures=$((failures + 1)) ;;
    esac
}

status() { in_app curl -s -o /dev/null -w '%{http_code}' "http://localhost:8000$1" "${@:2}"; }
body() { in_app curl -s "http://localhost:8000$1" "${@:2}"; }
header() { in_app curl -s -D - -o /dev/null "http://localhost:8000$1" "${@:3}" | tr -d '\r' | grep -i "^$2:" | head -1 | cut -d' ' -f2-; }

echo "== the API"
check "/health is the API health check" "ok" "$(body /health | sed -n 's/.*"status":"\([a-z]*\)".*/\1/p')"
check "/api/health answers too" "200" "$(status /api/health)"

echo "== login"
TOKEN=$(in_app curl -s -X POST http://localhost:8000/api/auth/token \
    -H 'Content-Type: application/x-www-form-urlencoded' \
    --data-urlencode "username=smoke-admin" \
    --data-urlencode "password=$ADMIN_PASSWORD" |
    sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
if [ -z "$TOKEN" ]; then
    echo "FAIL login: no access token"
    failures=$((failures + 1))
else
    echo "ok   login returns a token"
    AUTH=(-H "Authorization: Bearer $TOKEN")
    check "an authenticated API read works" "200" "$(status /api/recipes "${AUTH[@]}")"
    # HOPPYBREW_DEMO_DATA=true on an empty database: the demo seed ran on the
    # migrated Postgres schema (release phase 3).
    check_contains "the demo data was seeded on first boot" '[Demo] ' \
        "$(body /api/recipes "${AUTH[@]}")"
    check_contains "...including the made-up shop" 'Example Homebrew Shop' \
        "$(body /api/suppliers "${AUTH[@]}")"
    check "an unknown /api path is 404" "404" "$(status /api/not-a-real-endpoint "${AUTH[@]}")"
    check_contains "...and it is JSON, not the app shell" '"detail"' \
        "$(body /api/not-a-real-endpoint "${AUTH[@]}")"
fi
check "an unauthenticated API call is 401" "401" "$(status /api/recipes)"
check_contains "...and that 401 is JSON too" '"detail"' "$(body /api/recipes)"

echo "== the app"
check "/ serves the app" "200" "$(status /)"
check_contains "...which is the Nuxt shell" "HoppyBrew" "$(body /)"
check "a deep link serves the app" "200" "$(status /batches/12)"
check_contains "...and boots the same shell" "/_nuxt/" "$(body /batches/12)"
check "a page route serves the app" "200" "$(status /dashboard)"
check "/login serves the app" "200" "$(status /login)"
check "a legacy path redirects" "302" "$(status /styles)"
check "...to its new home" "/beer-styles" "$(header /styles location)"

ASSET=$(in_app sh -c 'ls /home/app/static/_nuxt/*.js | head -1 | sed "s|/home/app/static||"')
check "a build asset is served" "200" "$(status "$ASSET")"
check "...and is immutable" "public, max-age=31536000, immutable" "$(header "$ASSET" cache-control)"
check "the shell must revalidate" "no-cache" "$(header / cache-control)"
check "a missing asset stays a 404" "404" "$(status /_nuxt/not-a-real-chunk.js)"
check_contains "...and is not the app shell" "Not Found" "$(body /_nuxt/not-a-real-chunk.js)"

# Compression (#380). The largest chunk, because a tiny one is deliberately
# left as it is.
BIG_ASSET=$(in_app sh -c 'ls -S /home/app/static/_nuxt/*.js | head -1 | sed "s|/home/app/static||"')
check "the largest chunk is gzipped for a client that accepts it" "gzip" \
    "$(header "$BIG_ASSET" content-encoding -H 'Accept-Encoding: gzip')"
check "...and sent as it is to one that does not" "" \
    "$(header "$BIG_ASSET" content-encoding -H 'Accept-Encoding: identity')"
check "an API response is not compressed" "" \
    "$(header /api/health content-encoding -H 'Accept-Encoding: gzip')"

echo "== the container"
check "runs as a non-root user" "app" "$(in_app whoami)"
check "uploads live where the host mount expects them" "yes" \
    "$(in_app sh -c 'test -w /home/app/uploads && echo yes || echo no')"
check "no Node runtime in the image" "none" \
    "$(in_app sh -c 'command -v node >/dev/null && echo node || echo none')"

echo
if [ "$failures" -eq 0 ]; then
    echo "all smoke checks passed against $IMAGE"
else
    echo "$failures smoke check(s) failed against $IMAGE"
    docker logs "$APP_NAME" 2>&1 | tail -40
    exit 1
fi
