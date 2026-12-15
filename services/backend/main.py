import os
from contextlib import asynccontextmanager
import jwt
from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler
from slowapi.middleware import SlowAPIMiddleware
from api.router import router
from api.endpoints import health as health_endpoints
from api.endpoints.device_ingest import ISPINDEL_INGEST_PATH
from api.endpoints.reauth import REAUTH_PATH
from api.endpoints import csp_report
from fastapi.middleware.cors import CORSMiddleware
from logger_config import get_logger
from config import settings
from rate_limit import limiter
from auth import CSRF_DETAIL, csrf_satisfied, request_token
from utils.upload_limits import UploadBodyLimitMiddleware
from app_version import get_version

tags_metadata = [
    {
        "name": "system",
        "description": "Operational endpoints covering service status and platform metadata.",
    },
    {
        "name": "recipes",
        "description": "Create, update, and manage beer recipes with detailed ingredient breakdowns.",
    },
    {
        "name": "batches",
        "description": "Track brewery batches, their states, and production metrics.",
    },
    {
        "name": "hops",
        "description": "Manage hop inventory, varieties, and usage characteristics.",
    },
    {
        "name": "miscs",
        "description": "Maintain miscellaneous adjuncts such as spices, finings, and additives.",
    },
    {
        "name": "yeasts",
        "description": "Store yeast strains, fermentation profiles, and attenuation data.",
    },
    {
        "name": "fermentables",
        "description": "Catalog fermentable ingredients including grains, sugars, and extracts.",
    },
    {
        "name": "health",
        "description": "Health monitoring endpoints for infrastructure integrations.",
    },
    {
        "name": "logs",
        "description": "Access brewing logs for audit trails and troubleshooting.",
    },
    {
        "name": "questions",
        "description": "Manage knowledge-base questions and decision-tree prompts.",
    },
    {
        "name": "style_guidelines",
        "description": "Reference style guidelines to benchmark recipe characteristics.",
    },
    {
        "name": "styles",
        "description": "Interact with BJCP style entries and metadata.",
    },
    {
        "name": "references",
        "description": "Link external brewing references and educational resources.",
    },
    {
        "name": "mash_profiles",
        "description": "Configure mash profiles and temperature schedules.",
    },
    {
        "name": "water_profiles",
        "description": "Manage brewing water chemistry and target mineral profiles.",
    },
    {
        "name": "equipment_profiles",
        "description": "Capture equipment configurations, efficiencies, and boil-off rates.",
    },
    {
        "name": "fermentation",
        "description": "Track fermentation progress with gravity, temperature, and pH readings over time.",
    },
    {
        "name": "user",
        "description": "User account endpoints for authentication and profile management.",
    },
    {
        "name": "refresh-beer-styles",
        "description": "Utility endpoints to refresh beer style datasets and cached content.",
    },
    {
        "name": "homeassistant",
        "description": (
            "HomeAssistant integration endpoints for monitoring brewing "
            "batches. Off unless HOPPYBREW_HOME_ASSISTANT=true."
        ),
    },
    {
        "name": "calculators",
        "description": "Brewing calculation utilities for strike water, ABV, priming sugar, yeast starters, and more.",
    },
    {
        "name": "suppliers",
        "description": (
            "Manage supplier information, scraper configurations, and "
            "automated product imports from brewing supply websites."
        ),
    },
]

# Get logger instance
logger = get_logger("main")

#: The one prefix every API route is served under (#378).
API_PREFIX = "/api"


def _docs_config(production: bool, docs: str = "signed-in") -> dict:
    """FastAPI docs endpoints config (issue #217).

    The interactive docs and the OpenAPI schema describe the whole API, so
    they are disabled entirely in production or with ``API_DOCS=off``. Otherwise
    they stay at their conventional paths; who may read them is the allowlist's
    business (``_build_public_auth_paths``): a signed-in browser by default.
    """
    if production or docs == "off":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


def _build_public_auth_paths(production: bool, docs: str = "signed-in") -> set:
    """Explicit allowlist of paths that never require authentication (issue #217).

    Keep this SMALL. Everything not listed here requires a valid token (the
    enforce_authentication middleware) plus, per-router, an active user and an
    appropriate role (see api/router.py).

    Membership is tested by **equality**, never by prefix, so an entry here
    opens exactly one path and nothing below it.
    """
    paths = {
        # Service heartbeat / load-balancer probes. "/" and "/health" are the
        # two routes defined on the app itself; "/api/health" is the router's.
        "/", "/health", f"{API_PREFIX}/health",
        f"{API_PREFIX}/auth/token",  # login: issues the token itself
        # Sign-out (#614) only removes the session cookie, and must work when
        # the token in it has expired. The route asks for the CSRF header.
        f"{API_PREFIX}/auth/logout",
        # Device ingest. A brewing device runs stock firmware: it
        # cannot log in, and it cannot pass Cloudflare Access. It presents a
        # random per-device token instead, which the route itself verifies
        # before it does anything else -- this entry only gets it past the JWT
        # check. The string comes from the route definition so the allowlist
        # and the route cannot drift apart. One spelling: the router is
        # mounted under /api only (#378).
        f"{API_PREFIX}{ISPINDEL_INGEST_PATH}",
        # The Cloudflare Access re-authentication bounce (#433). A top-level
        # navigation carries no Authorization header. Since #614 it carries
        # the session cookie, if there is one, but the bounce has to work for
        # a browser whose app session has lapsed as well. Without this entry
        # we would answer 401 before Access ever got to show its login page,
        # and the "Sign in again" button would appear to do nothing. The
        # route reads nothing and returns a path the caller sent.
        f"{API_PREFIX}{REAUTH_PATH}",
        # CSP violation reports (#574). The browser posts them on its own,
        # with no Authorization header. The route only logs a sanitised
        # summary, caps the body and is rate-limited; see
        # api/endpoints/csp_report.py.
        f"{API_PREFIX}{csp_report.CSP_REPORT_PATH}",
    }
    # API docs/OpenAPI are public only with API_DOCS=public, and never in
    # production. By default (API_DOCS=signed-in) they need the session cookie
    # or a token like any API path: the browser that signed in to the app
    # sends its cookie (path "/") when it opens /docs. Until 2.1.0 they were
    # public whenever PRODUCTION was false, which the example setup is. In
    # production they are also disabled at the app level (see _docs_config),
    # so this is defence in depth for any residual route. They are app-level
    # routes, so they have no /api spelling.
    if not production and docs == "public":
        paths |= {"/docs", "/redoc", "/openapi.json"}
    return paths


def _auth_is_enforced() -> bool:
    """Does a request need a token right now? (Matches enforce_authentication.)

    The admin-account step needs the same answer the middleware gives: under
    ``TESTING=1`` or with ``AUTH_ENABLED`` off nothing is behind a token, so a
    database with no admin is not a problem to report.
    """
    return settings.AUTH_ENABLED and os.getenv("TESTING") != "1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown for the FastAPI application.

    Three named steps, and **every one of them stops startup if it fails**
    (#219 T3). There is deliberately no ``except Exception: logger.warning(...)``
    left in here: each step runs immediately after the migration that just
    succeeded, so a failure is a defect, and a warning on a boot path is a line
    nobody reads. What used to be here and is gone: the legacy create_all
    adoption (one release only, ran 2026-10-21), the inventory-ledger bootstrap
    (a duplicate of archived revision ``0015_inv_to_ledger`` that only ever
    served dev seeds - ``seed_data.py`` writes the ledger itself now) and the
    profile housekeeping that deleted value-identical profiles and renamed rows
    on every boot (#383; measured as a 0-row no-op on live before deleting it).
    """
    # Startup
    logger.info("Starting HoppyBrew API")

    # Initialize database on startup (not at import time)
    from database import initialize_database
    import Database.Models  # noqa: F401 - Ensure all models are loaded into metadata

    logger.info("Initializing database connection")
    engine = initialize_database()

    # Schema management (#115, #219): Alembic migrations are the only source of
    # truth for PostgreSQL (production); SQLite (tests/dev) still uses
    # create_all. There is deliberately no fallback here - a migration failure
    # propagates, this lifespan raises and the container stays unhealthy,
    # instead of quietly falling back to create_all and serving a schema nobody
    # declared (which is how the live schema came to be 124 structural
    # differences away from what the chain builds).
    #
    # Stops startup on failure.
    logger.info("Ensuring database schema")
    from modules.schema_manager import ensure_schema

    action = ensure_schema(engine)
    logger.info("Database schema ready (%s)", action)

    from database import SessionLocal
    from modules.admin_account import ensure_admin_account
    from modules.seed_catalog import ensure_default_source_water

    with SessionLocal() as db:
        # A default RO (neutral) source water profile (issue #37). The one seed
        # that stays startup code: the water calculator cannot produce a number
        # without *a* source profile to start from, so re-creating it when it is
        # missing is an invariant rather than a surprise. The target water
        # profiles and the fermentation templates - seeded by archived revisions
        # that never ran on live - live in the 0042_seed_catalog migration
        # instead, so deleting a template makes it stay deleted (#219).
        #
        # Stops startup on failure.
        ensure_default_source_water(db, logger=logger)

        # The admin account: seed it when HOPPYBREW_ADMIN_PASSWORD is set,
        # force-reset it when HOPPYBREW_ADMIN_RESET is also set, and otherwise
        # report what is in the database. Only one state is a problem - auth
        # enforced with no active admin at all - and it is reported at ERROR
        # and through /health rather than by refusing to start, because nothing
        # is at risk, just unusable. Live (auth on, no admin password, admin
        # already in the database) reports "present" and logs nothing.
        #
        # Stops startup on failure; ADMIN_MISSING is a report, not a failure.
        admin_state = ensure_admin_account(
            db, settings, auth_enforced=_auth_is_enforced(), logger=logger
        )

        # Demo data (release phase 3): only with HOPPYBREW_DEMO_DATA=true and
        # only on a database with no recipes at all, so an install that never
        # set the variable, or that has any data, is never touched. Removable
        # with ``python -m seeds demo --remove``. Stops startup on failure,
        # like the steps above.
        from seeds.demo import seed_on_first_boot

        seed_on_first_boot(db, logger=logger)

    # Read by /health (api/endpoints/health.py).
    app.state.admin_account_state = admin_state

    # Tell a brewer (via their own ntfy, if they set one up) when a hydrometer
    # on a batch stops reporting. HoppyBrew has no scheduler, so this is one
    # asyncio task in this process; see modules/device_quiet for why. Not
    # started under TESTING=1. Its passes log their own failures, so it cannot
    # stop startup or the API.
    from modules.device_quiet import start_watch, stop_watch

    device_quiet_task = start_watch()

    # The video library's nightly YouTube sync (#560): the same kind of asyncio
    # task, for the same reason; see modules/video_library_sync. Not started
    # under TESTING=1, and a failed pass is logged, never raised.
    from modules import video_library_sync

    video_sync_task = video_library_sync.start_watch()

    # Plugins (modules/plugins.py): installed ``hoppybrew.plugins`` entry points
    # and the packages in HOPPYBREW_PLUGINS_DIR (unset: none). Their routers are
    # served under /api/plugins/<name> and their background tasks start here.
    # Unlike the steps above, a plugin that fails does NOT stop startup: the
    # loader logs it at ERROR and skips it, and /health says "degraded".
    from api.plugin_mount import mount_plugin_routers, start_plugin_tasks, stop_plugin_tasks
    from modules.plugins import get_registry

    plugin_registry = get_registry()
    app.state.plugins_failed = [p.name for p in plugin_registry.failed]
    mount_plugin_routers(app, plugin_registry, API_PREFIX)
    plugin_tasks = await start_plugin_tasks(plugin_registry)

    logger.info("HoppyBrew API started successfully")

    yield

    # Shutdown
    logger.info("Shutting down HoppyBrew API")
    await stop_watch(device_quiet_task)
    await video_library_sync.stop_watch(video_sync_task)
    await stop_plugin_tasks(plugin_tasks)


# Create the FastAPI app with lifespan management
app = FastAPI(
    title="HoppyBrew API",
    description=(
        "Programmatic interface for managing brewing data within the HoppyBrew platform. "
        "The API exposes functionality for recipes, ingredient inventories, production batches, "
        "and system configuration, enabling integrations with taproom dashboards, IoT sensors, "
        "and administrative tooling."
    ),
    version=get_version(),
    contact={
        "name": "HoppyBrew Team",
        "url": "https://github.com/hoppybrew/hoppybrew",
        "email": "support@hoppybrew.io",
    },
    terms_of_service="https://github.com/hoppybrew/hoppybrew/blob/main/README.md",
    license_info={
        "name": "GNU Affero General Public License v3.0 or later",
        "url": "https://www.gnu.org/licenses/agpl-3.0.html",
    },
    openapi_tags=tags_metadata,
    swagger_ui_parameters={
        "defaultModelsExpandDepth": 0,
        "docExpansion": "list",
        "displayRequestDuration": True,
    },
    lifespan=lifespan,
    # Disable interactive docs / OpenAPI schema in production (issue #217).
    **_docs_config(settings.PRODUCTION, settings.API_DOCS),
)
# The API lives under /api and nowhere else (#378). It used to be mounted at
# the root as well, so every endpoint answered at two URLs and /recipes,
# /batches, /settings, /suppliers and /references collided
# with the SPA's own page routes. What stays at the root is defined on the app
# itself, below: "/" and "/health" (the container healthcheck and the
# post-deploy check), plus the docs paths unless PRODUCTION or API_DOCS=off.
app.include_router(router, prefix=API_PREFIX)
# CSP violation reports (#574): public, so on the app rather than in
# api/router.py's guarded routers.
app.include_router(csp_report.router, prefix=API_PREFIX)


# Explicit, documented allowlist of paths that never require authentication
# (issue #217). Built from settings so /docs & /openapi.json are only public
# with API_DOCS=public outside production. See _build_public_auth_paths.
_PUBLIC_AUTH_PATHS = _build_public_auth_paths(settings.PRODUCTION, settings.API_DOCS)


# The interactive docs a browser opens by hand (2.1.1). Signed out, a browser
# asking for /docs used to get the API's bare JSON, {"detail":"Not
# authenticated"}. A request that asks for HTML gets this page instead, with
# the same 401; /openapi.json and every API client still get the JSON. Only
# while the docs are served at all (not in production, not API_DOCS=off).
DOCS_SIGN_IN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in to HoppyBrew first</title>
</head>
<body>
<main>
<h1>Sign in to HoppyBrew first</h1>
<p>The API documentation is for signed-in users.
<a href="/">Open HoppyBrew</a>, sign in, then come back to this page.</p>
</main>
</body>
</html>
"""


def _not_signed_in(request: Request, detail: str):
    """The 401 for a request without a usable token: a short HTML page for a
    browser opening the docs, the usual JSON for everything else."""
    accept = request.headers.get("accept", "")
    docs_pages = {app.docs_url, app.redoc_url} - {None}
    if request.url.path in docs_pages and "text/html" in accept.lower():
        return HTMLResponse(status_code=401, content=DOCS_SIGN_IN_HTML)
    return JSONResponse(status_code=401, content={"detail": detail})


# Auth enforcement middleware. Added BEFORE CORS so CORS (added after, hence
# outermost) still attaches headers to 401 responses. Validates the JWT only;
# per-endpoint role checks (e.g. admin-only register) use FastAPI dependencies.
@app.middleware("http")
async def enforce_authentication(request: Request, call_next):
    if not settings.AUTH_ENABLED or os.getenv("TESTING") == "1":
        return await call_next(request)
    path = request.url.path
    if request.method == "OPTIONS" or path in _PUBLIC_AUTH_PATHS:
        return await call_next(request)
    # The bearer header, else the browser's session cookie (#614); a write
    # authenticated by the cookie must also carry the CSRF header.
    token, from_cookie = request_token(request)
    if not token:
        return _not_signed_in(request, "Not authenticated")
    if not csrf_satisfied(request, from_cookie):
        return JSONResponse(status_code=403, content={"detail": CSRF_DETAIL})
    try:
        jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except Exception:
        return _not_signed_in(request, "Invalid or expired token")
    return await call_next(request)


# Upload size cap (#523): a multipart body larger than the biggest upload limit
# is a 413 before Starlette's form parser spools it to a temporary file. The
# exact per-endpoint limits are applied while each handler reads the file
# (utils/upload_limits.py). Every other body (JSON) is capped too (#554): 1 MB
# by default, more for the bulk imports and a recipe carrying a photo.
# Registered before CORS so a 413 carries CORS headers.
app.add_middleware(UploadBodyLimitMiddleware)


# Rate limiting (slowapi). The limiter applies the global default limit to every
# request via SlowAPIMiddleware; sensitive endpoints add stricter per-route limits
# with @limiter.limit(...). Registered before CORS (added below, hence outermost)
# so 429 responses still carry CORS headers.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)


# Add CORS middleware to allow requests from the frontend

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=settings.CORS_ALLOW_METHODS,
    allow_headers=settings.CORS_ALLOW_HEADERS,
)


# Add exception handler for all unhandled exceptions to ensure CORS headers are present
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global exception handler that ensures CORS headers are included in error responses.
    This prevents CORS errors from masking the actual backend errors.
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)

    # Create a JSON response with CORS headers
    response = JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal Server Error"},
    )

    # Add CORS headers manually to ensure they're present
    origin = request.headers.get("origin", "").lower()
    # Normalize origins list for case-insensitive comparison
    normalized_origins = [o.lower() for o in settings.cors_origins_list]
    if origin and origin in normalized_origins:
        # Use the original case from the request
        response.headers["Access-Control-Allow-Origin"] = request.headers.get(
            "origin", ""
        )
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "*"

    return response


class ServiceStatus(BaseModel):
    message: str
    status: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "Welcome to the HoppyBrew API",
                "status": "online",
            }
        }
    )


@app.get(
    "/",
    tags=["system"],
    summary="Service heartbeat",
    response_description="A short status message confirming the API is operational.",
    response_model=ServiceStatus,
)
async def read_main():
    """
    Lightweight heartbeat check that confirms the API is reachable.
    """
    return ServiceStatus(message="Welcome to the HoppyBrew API", status="online")


# "/health" at the root is the one API route that keeps a second address
# (#378), because two things outside the browser read it there: the image's
# own HEALTHCHECK (``curl -f http://localhost:8000/health``) and the
# post-deploy check, which compares ``revision`` in the body with the commit it
# meant to ship (documents/guides/UPGRADE_AND_ROLLBACK.md). So it has to be the
# same handler as /api/health -- status, detail, version and revision -- and
# not a lookalike. While the router was mounted at the root, its /health
# answered here and a simpler ``health_check`` defined in this file was never
# reached; that dead copy is gone, and this registration makes the arrangement
# explicit instead of an accident of route order.
app.add_api_route(
    "/health",
    health_endpoints.health_check,
    methods=["GET"],
    tags=["system"],
    summary="Health check endpoint",
    response_description="Health indicators and the build that is answering.",
    response_model=health_endpoints.HealthResponse,
)
