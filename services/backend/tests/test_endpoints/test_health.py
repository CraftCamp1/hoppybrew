"""/health, including the degraded state #219 T3 added."""

from api.endpoints.health import HEALTHY_DETAIL
from modules.admin_account import ADMIN_MISSING, ADMIN_MISSING_DETAIL, ADMIN_PRESENT


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    response_data = response.json()
    assert response_data["status"] == "ok"
    assert response_data["detail"] == HEALTHY_DETAIL


def test_health_reports_degraded_when_no_admin_account_exists(client):
    """The one startup state that reaches a user: nobody can log in.

    Startup records it on ``app.state`` (``modules/admin_account.py``) and this
    endpoint is where an operator without shell access can see it.
    """
    previous = getattr(client.app.state, "admin_account_state", None)
    client.app.state.admin_account_state = ADMIN_MISSING
    try:
        response = client.get("/health")

        # 200 on purpose: Docker's HEALTHCHECK (curl -f) and both frontend
        # consumers only look at response.ok, so a non-2xx would turn an
        # unconfigured admin into an unhealthy container and a "cannot reach
        # the database" banner. The signal is in the body.
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "degraded"
        assert body["detail"] == ADMIN_MISSING_DETAIL
        assert "HOPPYBREW_ADMIN_PASSWORD" in body["detail"]
    finally:
        client.app.state.admin_account_state = previous


def test_health_is_ok_for_every_other_admin_state(client):
    previous = getattr(client.app.state, "admin_account_state", None)
    client.app.state.admin_account_state = ADMIN_PRESENT
    try:
        assert client.get("/health").json()["status"] == "ok"
    finally:
        client.app.state.admin_account_state = previous


def test_health_is_served_at_the_root_and_under_the_api_prefix(root_client):
    """Two addresses, one handler (#378).

    The SPA calls /api/health on its own origin. The image's
    HEALTHCHECK and the post-deploy check call /health, and the second of
    those reads ``revision`` out of the body -- so the root address has to be
    the same endpoint, not a simpler heartbeat that merely answers 200.
    """
    at_root = root_client.get("/health")
    under_api = root_client.get("/api/health")
    assert at_root.status_code == under_api.status_code == 200
    assert at_root.json() == under_api.json()
    assert set(at_root.json()) == {"status", "detail", "version", "revision"}
    assert at_root.json()["status"] == "ok"


def test_health_names_the_build_that_answers(root_client, monkeypatch):
    """A deploy is checked against the commit it meant to ship (CI/CD, 7 Dec 2026).

    ``revision`` comes from the ``GIT_SHA`` the image was built with, cut to
    12 characters; ``version`` from the VERSION file.
    """
    import app_version

    monkeypatch.setenv("GIT_SHA", "655502a4c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6")
    app_version.get_git_sha.cache_clear()
    try:
        # At the root, where the post-deploy check reads it...
        body = root_client.get("/health").json()
        assert body["revision"] == "655502a4c1d2"
        assert body["version"] == app_version.get_version()
        # ...and under /api, where the app does.
        assert root_client.get("/api/health").json()["revision"] == "655502a4c1d2"
    finally:
        app_version.get_git_sha.cache_clear()


def test_health_says_nothing_beyond_status_and_build(client):
    """Public and unauthenticated: the field list is the whole contract."""
    assert set(client.get("/health").json()) == {"status", "detail", "version", "revision"}
