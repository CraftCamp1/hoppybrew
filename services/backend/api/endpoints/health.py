from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app_version import get_build_date, get_git_sha, get_version
from modules.admin_account import ADMIN_MISSING, ADMIN_MISSING_DETAIL

# What a healthy service says. Deliberately narrower than the sentence this
# replaced ("Database, cache, and background workers are healthy."), which was
# reassuring regardless of the truth: this endpoint does not probe the database,
# the cache or any worker, and claiming it does is how a health check stops
# being worth reading.
HEALTHY_DETAIL = "API is up; the database schema was migrated at startup."

router = APIRouter()


def plugins_failed_detail(count: int) -> str:
    what = "1 plugin failed to load and was" if count == 1 else f"{count} plugins failed to load and were"
    return f"API is up, but {what} skipped; see the log or /api/plugins."


class HealthResponse(BaseModel):
    status: str
    detail: str
    # Which build is answering. The post-deploy check compares ``revision``
    # with the commit it meant to deploy (documents/guides/UPGRADE_AND_ROLLBACK.md):
    # a container that is "healthy" but still the old image is the failure a
    # status-only probe cannot see. Both values are already public -- in the
    # image tag and the UI version badge -- so nothing new leaves the house.
    version: str
    revision: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "detail": "API is up; the database schema was migrated at startup.",
                "version": "2.17.0",
                "revision": "655502a4c1d2",
            }
        }
    )


class VersionResponse(BaseModel):
    version: str
    git_sha: str
    build_date: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "version": "2.17.0",
                "git_sha": "a1b2c3d4e5f6",
                "build_date": "2026-06-08",
            }
        }
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health probe",
    response_description="Health indicators for dependent services.",
)
async def health_check(request: Request):
    """Readiness probe consumed by monitoring, the frontend and Docker.

    Reports ``degraded`` when startup found no active admin account and no
    ``HOPPYBREW_ADMIN_PASSWORD`` to create one with (#219 T3): the app runs, but
    nobody can log in, so the auth middleware answers 401 to every other path.
    Also ``degraded`` when a plugin failed to load and was skipped: what it
    adds (a shop's scraper, say) is missing.

    The status code stays **200** in that case, on purpose. Docker's
    ``HEALTHCHECK curl -f .../health`` and both frontend consumers only look at
    ``response.ok``, so a non-2xx here would turn an unconfigured admin into an
    unhealthy container and a "cannot reach the database" banner - a worse lie
    than the one this endpoint used to tell. The honest signal is in ``status``
    and ``detail``, which no consumer breaks on.
    """
    admin_state = getattr(request.app.state, "admin_account_state", None)
    build = {"version": get_version(), "revision": get_git_sha()}
    if admin_state == ADMIN_MISSING:
        return HealthResponse(status="degraded", detail=ADMIN_MISSING_DETAIL, **build)
    # A plugin that failed to load was skipped (modules/plugins.py). Counted,
    # not named: this endpoint is public. GET /api/plugins names them.
    plugins_failed = getattr(request.app.state, "plugins_failed", None) or []
    if plugins_failed:
        return HealthResponse(status="degraded", detail=plugins_failed_detail(len(plugins_failed)), **build)
    return HealthResponse(status="ok", detail=HEALTHY_DETAIL, **build)


@router.get(
    "/version",
    response_model=VersionResponse,
    summary="Service version",
    response_description="Backend version plus git commit and build date.",
)
async def version_info():
    """Report the backend's version (single source of truth, issue #131) along
    with the git commit and build date so 'what's deployed' is unambiguous."""
    return VersionResponse(
        version=get_version(),
        git_sha=get_git_sha(),
        build_date=get_build_date(),
    )
