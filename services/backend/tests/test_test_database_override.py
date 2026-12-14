"""Every test talks to the test database, whatever an earlier test left (#662).

``test_yeast_management.py`` used to point the app at a database file of its
own when it was imported, and never undid it. Conftest's per-test set-up kept
any override it found, so a later test that sent its requests without the
``client`` fixture went to that file. It had no tables, or, under
pytest-xdist, the tables another worker was busy with. That made #661's
``test_unexpected_failure_is_500`` answer 404 on CI.

Here an override is left behind on purpose, by a module-scoped fixture that
runs before conftest's set-up, and a plain ``TestClient`` (no ``client``
fixture) must still reach the test database.
"""

import pytest
from fastapi.testclient import TestClient

from database import get_db
from Database.Models.Suppliers.supplier import ScrapingSupplier
from main import app


def _somewhere_else():
    raise AssertionError("a request used the override an earlier test left behind")
    yield  # pragma: no cover - makes this a generator dependency, like get_db


@pytest.fixture(scope="module")
def override_left_behind():
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _somewhere_else
    yield
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous


def test_a_request_reaches_the_test_database(override_left_behind, db_session):
    supplier = ScrapingSupplier(
        name="Override Malt Co",
        website_url="https://example.test",
        country_code="SK",
        currency="EUR",
    )
    db_session.add(supplier)
    db_session.commit()

    api = TestClient(app, base_url="http://testserver/api")
    response = api.get(f"/suppliers/{supplier.id}")

    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Override Malt Co"
