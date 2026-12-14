from unittest.mock import mock_open, patch

import pytest

import config
from auth import get_password_hash
from Database.Models.users import Users, UserRole

PASSWORD = "pw12345678"


def test_get_logs_returns_file_contents(client):
    with patch(
        "api.endpoints.logs.open", mock_open(read_data="log entry"), create=True
    ):
        response = client.get("/logs")

    assert response.status_code == 200
    assert response.json() == {"log_content": "log entry"}


def test_get_logs_missing_file_returns_empty_content(client):
    with patch(
        "api.endpoints.logs.open",
        side_effect=FileNotFoundError("missing"),
        create=True,
    ):
        response = client.get("/logs")

    assert response.status_code == 200
    assert response.json() == {"log_content": ""}


# ---------------------------------------------------------------------------
# Who may read the log
# ---------------------------------------------------------------------------
#
# The log holds request paths, usernames and stack traces from every session.
# It was behind ``require_active_user``, so any signed-in account could read
# it -- the read-only ``viewer`` role included. It is an admin's now.
#
# The two tests above run with ``AUTH_ENABLED`` off (the suite default) and
# keep passing: like every router guard this one is a no-op then, so a
# development install without accounts still has its log viewer.


@pytest.fixture
def auth_enabled(monkeypatch):
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)


def _headers_for(client, db_session, role):
    username = f"logs_{role.value}"
    db_session.add(
        Users(
            username=username,
            email=f"{username}@example.com",
            hashed_password=get_password_hash(PASSWORD),
            role=role,
            is_active=True,
        )
    )
    db_session.commit()
    response = client.post(
        "/auth/token", data={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _read_log(client, headers=None):
    with patch(
        "api.endpoints.logs.open", mock_open(read_data="log entry"), create=True
    ):
        return client.get("/logs", headers=headers or {})


def test_an_admin_reads_the_log(client, db_session, auth_enabled):
    response = _read_log(client, _headers_for(client, db_session, UserRole.admin))
    assert response.status_code == 200
    assert response.json() == {"log_content": "log entry"}


@pytest.mark.parametrize("role", [UserRole.brewer, UserRole.viewer])
def test_nobody_else_reads_the_log(client, db_session, auth_enabled, role):
    response = _read_log(client, _headers_for(client, db_session, role))
    assert response.status_code == 403
    assert "log entry" not in response.text


def test_the_log_needs_a_token(client, auth_enabled):
    response = _read_log(client)
    assert response.status_code == 401
    assert "log entry" not in response.text


def test_the_log_has_one_address(client, db_session, auth_enabled):
    """``/api/logs`` and nothing else (#378).

    The route used to be declared as ``/api/logs`` on a router that was mounted
    at the root and again under ``/api``, so the log answered at ``/api/logs``
    (the one the Log page calls) and at ``/api/api/logs``. Both were guarded;
    now the second one, and the bare ``/logs``, are simply not routes.
    """
    admin = _headers_for(client, db_session, UserRole.admin)
    with patch(
        "api.endpoints.logs.open", mock_open(read_data="log entry"), create=True
    ):
        # Absolute URLs: the full path is the point, so nothing is prepended.
        root = "http://testserver"
        assert client.get(f"{root}/api/logs", headers=admin).status_code == 200
        assert client.get(f"{root}/api/api/logs", headers=admin).status_code == 404
        assert client.get(f"{root}/logs", headers=admin).status_code == 404


# ---------------------------------------------------------------------------
# One log file path
# ---------------------------------------------------------------------------
#
# The logger writes to LOG_FILE (default /tmp/hoppybrew.log). Settings had a
# default of its own, ./logs/hoppybrew.log, that nothing wrote to, and the log
# endpoint read the environment itself instead of the settings (#236).


def test_settings_default_log_file_is_the_file_the_logger_writes(monkeypatch):
    from config import Settings
    from logger_config import DEFAULT_LOG_FILE

    monkeypatch.delenv("LOG_FILE", raising=False)

    assert Settings().LOG_FILE == DEFAULT_LOG_FILE


def test_get_logs_reads_the_configured_log_file(client, tmp_path, monkeypatch):
    log_file = tmp_path / "configured.log"
    log_file.write_text("configured entry\n", encoding="utf-8")
    monkeypatch.delenv("LOG_FILE", raising=False)
    monkeypatch.setattr(config.settings, "LOG_FILE", str(log_file))

    response = client.get("/logs")

    assert response.status_code == 200
    assert response.json() == {"log_content": "configured entry\n"}
