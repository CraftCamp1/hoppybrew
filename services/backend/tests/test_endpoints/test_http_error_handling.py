"""Regression tests for issue #231.

The old endpoint pattern wrapped every handler body in
``except Exception: raise HTTPException(status_code=400, detail=str(e))``.
That turned server/programming faults into a misleading client-fault ``400``
and echoed raw internal exception strings back to the caller.

These tests pin the new behaviour delivered by ``utils.http_errors``:

* a database ``IntegrityError`` (client-attributable) becomes a ``409``,
* an unexpected exception becomes a sanitized ``500`` with no internal
  details leaked to the caller, and
* the same failure behaves identically on the POST and the PUT of a
  resource (previously the sibling PUT had no handler at all).
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from main import app
from database import get_db


# A string that must never appear in an HTTP response body: it stands in for
# raw internal exception detail that used to be leaked via ``str(e)``.
SECRET_INTERNAL = "secret-internal-column-xyz-42"

HOP_PAYLOAD = {"name": "Cascade", "origin": "USA", "alpha": 5.5, "form": "Pellet"}


class _FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._result


class _FakeSession:
    """Minimal Session stand-in whose ``commit`` raises a chosen error."""

    def __init__(self, commit_exc, existing=None):
        self._commit_exc = commit_exc
        self._existing = existing
        self.rolled_back = False

    def add(self, obj):
        pass

    def query(self, *args, **kwargs):
        return _FakeQuery(self._existing)

    def commit(self):
        raise self._commit_exc

    def refresh(self, obj):
        pass

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


def _client_with_session(session):
    def _override():
        yield session

    app.dependency_overrides[get_db] = _override
    # raise_server_exceptions=False so the global handler's sanitized 500
    # response is returned to us instead of the exception propagating.
    return TestClient(
        app, base_url="http://testserver/api", raise_server_exceptions=False
    )


def _integrity_error():
    return IntegrityError(
        "INSERT INTO ...",
        {},
        Exception(f"UNIQUE constraint failed: {SECRET_INTERNAL}"),
    )


def test_integrity_error_returns_409_on_post():
    session = _FakeSession(_integrity_error())
    client = _client_with_session(session)

    resp = client.post("/inventory/hops", json=HOP_PAYLOAD)

    assert resp.status_code == 409
    assert SECRET_INTERNAL not in resp.text
    assert session.rolled_back is True


def test_integrity_error_returns_409_on_put():
    # Sibling PUT of the same resource must behave identically to POST.
    existing = SimpleNamespace(id=1, name="old", origin="USA", alpha=1.0, form="Pellet")
    session = _FakeSession(_integrity_error(), existing=existing)
    client = _client_with_session(session)

    resp = client.put("/inventory/hops/1", json=HOP_PAYLOAD)

    assert resp.status_code == 409
    assert SECRET_INTERNAL not in resp.text
    assert session.rolled_back is True


def test_unexpected_exception_returns_sanitized_500():
    session = _FakeSession(RuntimeError(SECRET_INTERNAL))
    client = _client_with_session(session)

    resp = client.post("/inventory/hops", json=HOP_PAYLOAD)

    assert resp.status_code == 500
    # No raw internal detail is leaked; the caller only sees a generic message.
    assert SECRET_INTERNAL not in resp.text
    assert resp.json()["detail"] == "Internal Server Error"
    # The session is still rolled back on the server fault path.
    assert session.rolled_back is True


def test_post_and_put_agree_on_unexpected_exception():
    """POST and PUT of the same resource both yield a sanitized 500."""
    post_session = _FakeSession(RuntimeError(SECRET_INTERNAL))
    post_resp = _client_with_session(post_session).post(
        "/inventory/hops", json=HOP_PAYLOAD
    )

    existing = SimpleNamespace(id=1, name="old", origin="USA", alpha=1.0, form="Pellet")
    put_session = _FakeSession(RuntimeError(SECRET_INTERNAL), existing=existing)
    put_resp = _client_with_session(put_session).put(
        "/inventory/hops/1", json=HOP_PAYLOAD
    )

    assert post_resp.status_code == put_resp.status_code == 500
    assert SECRET_INTERNAL not in post_resp.text
    assert SECRET_INTERNAL not in put_resp.text
