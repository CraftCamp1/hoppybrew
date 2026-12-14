"""The three upload imports do their database work off the event loop (#615).

``POST /recipes/import/beerxml``, ``POST /suppliers/{id}/import-csv`` and
``POST /suppliers/{id}/import-json`` have to be ``async`` to await the upload,
but everything after that (finding the supplier, parsing the file, inserting
or upserting every row, the commits) is blocking work on a sync ``Session``.
Done inside the coroutine, it stalls every other request until the import is
over: the same problem #230 fixed for the rest of the API.

The tests here check three things:

* every ``Session`` call an import makes runs in a thread with no event loop
  (a thread-pool worker), and so does parsing the file;
* while a slow import is in progress, the API still answers another request;
* the answers are unchanged: the 404 for an unknown supplier still comes
  before the upload is read, a write conflict is still a 409 and any other
  failure a 500. The size and row limits (413) and the bad-file 400s are
  pinned in ``test_upload_size_limits.py``.
"""

import asyncio
import io
import json
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import settings
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from main import app
from modules import recipe_service, supplier_service
from tests.test_endpoints.test_beerxml_endpoints import SAMPLE_BEERXML


SUPPLIER_CSV = (
    "name,category,price,currency,url,sku\n"
    "Pale Malt,malts,1.50,EUR,https://x.test/pale,SKU1\n"
).encode()

SUPPLIER_JSON = json.dumps(
    [{"name": "Pale Malt", "price": 1.5, "url": "https://x.test/pale", "sku": "SKU1"}]
).encode()

ALL_IMPORTS = pytest.mark.parametrize("kind", ["beerxml", "csv", "json"])
SUPPLIER_IMPORTS = pytest.mark.parametrize("kind", ["csv", "json"])


def _on_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


@pytest.fixture()
def supplier_id(db_session):
    supplier = ScrapingSupplier(
        name="Off Loop Malt Co",
        website_url="https://example.test",
        country_code="SK",
        currency="EUR",
    )
    db_session.add(supplier)
    db_session.commit()
    return supplier.id


def _upload(kind, supplier_id):
    """The path (under /api) and the multipart files of one import."""
    if kind == "beerxml":
        return "/recipes/import/beerxml", {
            "file": ("off_loop.xml", io.BytesIO(SAMPLE_BEERXML), "application/xml")
        }
    content, media = (
        (SUPPLIER_CSV, "text/csv") if kind == "csv" else (SUPPLIER_JSON, "application/json")
    )
    return f"/suppliers/{supplier_id}/import-{kind}", {
        "file": (f"products.{kind}", io.BytesIO(content), media)
    }


def _assert_imported_one(kind, response):
    assert response.status_code == 200, response.text
    if kind == "beerxml":
        assert response.json()["imported_count"] == 1, response.text
    else:
        assert response.json()["imported"] == 1, response.text


# --------------------------------------------------------------------------
# the work runs in a thread-pool worker
# --------------------------------------------------------------------------


@pytest.fixture()
def session_calls(monkeypatch):
    """Every ``execute``/``commit``/``flush``/``rollback`` on any ``Session``,
    with whether an event loop was running in the calling thread."""
    calls = []
    for name in ("execute", "commit", "flush", "rollback"):
        real = getattr(Session, name)

        def recording(self, *args, _real=real, _name=name, **kwargs):
            calls.append((_name, _on_event_loop()))
            return _real(self, *args, **kwargs)

        monkeypatch.setattr(Session, name, recording)
    return calls


@ALL_IMPORTS
def test_import_never_touches_the_session_on_the_event_loop(
    client, supplier_id, session_calls, kind
):
    path, files = _upload(kind, supplier_id)
    session_calls.clear()  # only what the request does

    response = client.post(path, files=files)

    _assert_imported_one(kind, response)
    assert any(name == "commit" for name, _ in session_calls), session_calls
    on_loop = [name for name, loop in session_calls if loop]
    assert on_loop == [], f"Session calls on the event loop: {on_loop}"


def test_beerxml_import_runs_off_the_event_loop(client, monkeypatch):
    real_import = recipe_service.import_beerxml
    seen = {}

    def recording_import(db, content, owner_id):
        seen["on_loop"] = _on_event_loop()
        return real_import(db, content, owner_id)

    monkeypatch.setattr(recipe_service, "import_beerxml", recording_import)

    path, files = _upload("beerxml", None)
    response = client.post(path, files=files)

    _assert_imported_one("beerxml", response)
    assert seen == {"on_loop": False}


@SUPPLIER_IMPORTS
def test_supplier_import_parses_and_writes_off_the_event_loop(
    client, supplier_id, monkeypatch, kind
):
    seen = {}
    names = [
        "get_import_supplier",
        "parse_csv_rows" if kind == "csv" else "parse_json_products",
        "import_rows",
    ]
    for name in names:
        real = getattr(supplier_service, name)

        def recording(*args, _real=real, _name=name, **kwargs):
            seen[_name] = _on_event_loop()
            return _real(*args, **kwargs)

        monkeypatch.setattr(supplier_service, name, recording)

    path, files = _upload(kind, supplier_id)
    response = client.post(path, files=files)

    _assert_imported_one(kind, response)
    assert seen == {name: False for name in names}


# --------------------------------------------------------------------------
# the API keeps answering during a slow import
# --------------------------------------------------------------------------

#: How long the stand-in slow import waits to be released. Long enough that
#: an import blocking the event loop is caught; it only runs out in that case.
SLOW_IMPORT_SECONDS = 3


@ALL_IMPORTS
def test_api_answers_other_requests_while_an_import_is_running(
    supplier_id, monkeypatch, kind
):
    """A slow import holds its worker until the test releases it. Meanwhile
    ``GET /health`` must answer. Were the import on the event loop, the
    health check could only run once the import had finished.

    The requests go through an ``httpx.AsyncClient`` on one event loop, so
    the two really are concurrent.
    """
    module, name = (
        (recipe_service, "import_beerxml")
        if kind == "beerxml"
        else (supplier_service, "import_rows")
    )
    real = getattr(module, name)
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def slow_import(*args, **kwargs):
        started.set()
        release.wait(timeout=SLOW_IMPORT_SECONDS)
        try:
            return real(*args, **kwargs)
        finally:
            finished.set()

    monkeypatch.setattr(module, name, slow_import)
    path, files = _upload(kind, supplier_id)

    async def scenario():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as http:
            upload = asyncio.create_task(http.post(f"/api{path}", files=files))
            try:
                while not started.is_set() and not upload.done():
                    await asyncio.sleep(0.01)
                assert started.is_set(), (await upload).text

                health = await http.get("/health")
                import_was_running = not finished.is_set()
            finally:
                release.set()
            return health, import_was_running, await upload

    health, import_was_running, response = asyncio.run(scenario())

    assert health.status_code == 200
    assert import_was_running, (
        "GET /health only answered after the import had finished: "
        "the import blocks the event loop"
    )
    _assert_imported_one(kind, response)


# --------------------------------------------------------------------------
# the answers are unchanged
# --------------------------------------------------------------------------


def _products(db_session, supplier_id):
    return db_session.query(SupplierProduct).filter_by(supplier_id=supplier_id).count()


@SUPPLIER_IMPORTS
def test_unknown_supplier_is_404(client, kind):
    path, files = _upload(kind, 999999)

    response = client.post(path, files=files)

    assert response.status_code == 404
    assert response.json()["detail"] == "Supplier not found"


@SUPPLIER_IMPORTS
def test_unknown_supplier_is_404_before_the_upload_is_read(
    client, monkeypatch, kind
):
    """The supplier is looked up first: an oversized file for a supplier that
    does not exist is a 404, not a 413."""
    monkeypatch.setattr(settings, "MAX_SUPPLIER_IMPORT_SIZE", 10)
    path, files = _upload(kind, 999999)

    response = client.post(path, files=files)

    assert response.status_code == 404


@SUPPLIER_IMPORTS
def test_write_conflict_is_409_and_writes_nothing(
    client, db_session, supplier_id, monkeypatch, kind
):
    def conflicting_import(*args, **kwargs):
        raise IntegrityError("INSERT", {}, Exception("unique"))

    monkeypatch.setattr(supplier_service, "import_rows", conflicting_import)
    path, files = _upload(kind, supplier_id)

    response = client.post(path, files=files)

    assert response.status_code == 409
    assert response.json()["detail"] == "Request conflicts with existing data"
    assert _products(db_session, supplier_id) == 0


@SUPPLIER_IMPORTS
def test_unexpected_failure_is_500(supplier_id, monkeypatch, kind):
    def broken_import(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(supplier_service, "import_rows", broken_import)
    path, files = _upload(kind, supplier_id)

    with TestClient(
        app, base_url="http://testserver/api", raise_server_exceptions=False
    ) as client:
        response = client.post(path, files=files)

    assert response.status_code == 500
    assert "boom" not in response.text
