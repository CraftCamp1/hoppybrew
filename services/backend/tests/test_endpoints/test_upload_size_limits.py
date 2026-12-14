"""Upload size caps (#523, found in the security review #524).

The BeerXML import, the references import, the Brewfather import, the two
supplier product imports and the two attachment uploads used to read or write
the whole file before checking its size. They now read
in chunks and answer 413 once the file passes its limit, and a multipart
body past the largest limit is refused before it is parsed at all. Each limit
is checked just under and just over.

Every other request body (JSON) is capped too (#554), with more room for the
bulk imports and a recipe write that carries a photo, and ``GET
/upload-limits`` gives the frontend the same numbers.
"""

import asyncio
import base64
import io
import json
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile

import Database.Models as models
import api.endpoints.order_attachments as order_attachments_module
import api.endpoints.recipe_attachments as recipe_attachments_module
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from config import settings
from utils import upload_limits
from utils.upload_limits import (
    CHUNK_SIZE,
    FORM_OVERHEAD,
    read_upload_capped,
    save_upload_capped,
)

BEERXML = (
    Path(__file__).resolve().parent.parent / "fixtures" / "beerxml_required_only.xml"
).read_bytes()

REFERENCES_XML = b"""<references>
  <reference>
    <name>Capped Ref</name>
    <url>http://capped.example</url>
  </reference>
</references>
"""


def _too_large(limit):
    return f"File too large. The maximum size is {limit / (1024 * 1024):g} MB."


@pytest.fixture()
def xml_limit(monkeypatch):
    """Set ``MAX_XML_UPLOAD_SIZE`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_XML_UPLOAD_SIZE", limit)
        return limit

    return set_limit


@pytest.fixture()
def attachment_limit(monkeypatch):
    """Set ``MAX_UPLOAD_SIZE`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE", limit)
        return limit

    return set_limit


@pytest.fixture()
def brewfather_limit(monkeypatch):
    """Set ``MAX_BREWFATHER_UPLOAD_SIZE`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_BREWFATHER_UPLOAD_SIZE", limit)
        return limit

    return set_limit


@pytest.fixture()
def supplier_import_limit(monkeypatch):
    """Set ``MAX_SUPPLIER_IMPORT_SIZE`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_SUPPLIER_IMPORT_SIZE", limit)
        return limit

    return set_limit


@pytest.fixture()
def supplier_row_limit(monkeypatch):
    """Set ``MAX_SUPPLIER_IMPORT_ROWS`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_SUPPLIER_IMPORT_ROWS", limit)
        return limit

    return set_limit


@pytest.fixture()
def json_limit(monkeypatch):
    """Set ``MAX_JSON_BODY_SIZE`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_JSON_BODY_SIZE", limit)
        return limit

    return set_limit


@pytest.fixture()
def bulk_json_limit(monkeypatch):
    """Set ``MAX_BULK_IMPORT_JSON_SIZE`` for one test."""

    def set_limit(limit):
        monkeypatch.setattr(settings, "MAX_BULK_IMPORT_JSON_SIZE", limit)
        return limit

    return set_limit


# --------------------------------------------------------------------------
# the defaults
# --------------------------------------------------------------------------


def test_default_limits():
    from config import Settings

    fresh = Settings()
    assert fresh.MAX_XML_UPLOAD_SIZE == 10 * 1024 * 1024
    assert fresh.MAX_UPLOAD_SIZE == 20 * 1024 * 1024
    assert fresh.MAX_BREWFATHER_UPLOAD_SIZE == 20 * 1024 * 1024
    assert fresh.MAX_SUPPLIER_IMPORT_SIZE == 5 * 1024 * 1024
    assert fresh.MAX_SUPPLIER_IMPORT_ROWS == 10_000
    assert fresh.MAX_JSON_BODY_SIZE == 1 * 1024 * 1024
    assert fresh.MAX_BULK_IMPORT_JSON_SIZE == 10 * 1024 * 1024


def test_limits_are_read_from_the_environment(monkeypatch):
    from config import Settings

    monkeypatch.setenv("MAX_BREWFATHER_UPLOAD_SIZE", "123")
    monkeypatch.setenv("MAX_SUPPLIER_IMPORT_SIZE", "456")
    monkeypatch.setenv("MAX_SUPPLIER_IMPORT_ROWS", "7")
    monkeypatch.setenv("MAX_JSON_BODY_SIZE", "89")
    monkeypatch.setenv("MAX_BULK_IMPORT_JSON_SIZE", "1011")
    fresh = Settings()
    assert fresh.MAX_BREWFATHER_UPLOAD_SIZE == 123
    assert fresh.MAX_SUPPLIER_IMPORT_SIZE == 456
    assert fresh.MAX_SUPPLIER_IMPORT_ROWS == 7
    assert fresh.MAX_JSON_BODY_SIZE == 89
    assert fresh.MAX_BULK_IMPORT_JSON_SIZE == 1011


# --------------------------------------------------------------------------
# the helpers
# --------------------------------------------------------------------------


def _upload_file(content):
    return UploadFile(file=io.BytesIO(content), filename="f.xml")


@pytest.mark.parametrize("size", [0, 1, CHUNK_SIZE, CHUNK_SIZE * 3 + 7])
def test_read_upload_capped_returns_everything_up_to_the_limit(size):
    content = bytes(range(256)) * (size // 256) + b"x" * (size % 256)
    assert asyncio.run(read_upload_capped(_upload_file(content), size)) == content


def test_read_upload_capped_stops_one_byte_over_the_limit():
    limit = CHUNK_SIZE * 2
    with pytest.raises(HTTPException) as caught:
        asyncio.run(read_upload_capped(_upload_file(b"x" * (limit + 1)), limit))
    assert caught.value.status_code == 413
    assert caught.value.detail == _too_large(limit)


def test_read_upload_capped_does_not_read_past_the_limit():
    """It stops at the first chunk past the limit, not at the end of the file."""
    source = io.BytesIO(b"x" * (CHUNK_SIZE * 50))
    with pytest.raises(HTTPException):
        asyncio.run(read_upload_capped(UploadFile(file=source), CHUNK_SIZE))
    assert source.tell() == CHUNK_SIZE * 2


def test_save_upload_capped_writes_a_file_at_the_limit(tmp_path):
    destination = tmp_path / "ok.bin"
    content = b"y" * (CHUNK_SIZE + 10)
    size = save_upload_capped(io.BytesIO(content), destination, len(content))
    assert size == len(content)
    assert destination.read_bytes() == content


def test_save_upload_capped_removes_the_partial_file(tmp_path):
    destination = tmp_path / "big.bin"
    source = io.BytesIO(b"z" * (CHUNK_SIZE * 50))
    with pytest.raises(HTTPException) as caught:
        save_upload_capped(source, destination, CHUNK_SIZE)
    assert caught.value.status_code == 413
    assert not destination.exists()
    assert source.tell() == CHUNK_SIZE * 2


# --------------------------------------------------------------------------
# BeerXML import
# --------------------------------------------------------------------------


def _import_beerxml(client, content):
    files = {"file": ("recipes.xml", io.BytesIO(content), "application/xml")}
    return client.post("/recipes/import/beerxml", files=files)


def test_beerxml_import_at_the_limit_is_imported(client, xml_limit):
    xml_limit(len(BEERXML))
    response = _import_beerxml(client, BEERXML)
    assert response.status_code == 200, response.text
    assert response.json()["imported_count"] == 1


def test_beerxml_import_over_the_limit_is_413(client, db_session, xml_limit):
    limit = xml_limit(len(BEERXML) - 1)
    before = db_session.query(models.Recipes).count()

    response = _import_beerxml(client, BEERXML)

    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(limit)
    assert db_session.query(models.Recipes).count() == before


# --------------------------------------------------------------------------
# references import
# --------------------------------------------------------------------------


def _import_references(client, content):
    files = {"file": ("refs.xml", io.BytesIO(content), "application/xml")}
    return client.post("/references/import", files=files)


@pytest.fixture()
def no_favicon_fetch(monkeypatch):
    monkeypatch.setattr(
        "api.endpoints.references.fetch_favicon", lambda url: "http://mock/fav.ico"
    )


def test_references_import_at_the_limit_is_imported(
    client, xml_limit, no_favicon_fetch
):
    xml_limit(len(REFERENCES_XML))
    response = _import_references(client, REFERENCES_XML)
    assert response.status_code == 200, response.text
    assert response.json()["imported_records"] == 1


def test_references_import_over_the_limit_is_413(
    client, db_session, xml_limit, no_favicon_fetch
):
    limit = xml_limit(len(REFERENCES_XML) - 1)
    response = _import_references(client, REFERENCES_XML)
    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(limit)
    assert db_session.query(models.References).count() == 0


# --------------------------------------------------------------------------
# Brewfather import
# --------------------------------------------------------------------------

BREWFATHER_EXPORT = json.dumps(
    {"_type": "Brewfather_Export_User_1", "data": {"recipes": [], "batches": []}}
).encode()


def _import_brewfather(client, content):
    files = {"file": ("export.json", io.BytesIO(content), "application/json")}
    return client.post("/imports/brewfather", files=files)


def test_brewfather_import_at_the_limit_is_imported(client, brewfather_limit):
    brewfather_limit(len(BREWFATHER_EXPORT))
    response = _import_brewfather(client, BREWFATHER_EXPORT)
    assert response.status_code == 200, response.text


def test_brewfather_import_over_the_limit_is_413(client, brewfather_limit, monkeypatch):
    limit = brewfather_limit(len(BREWFATHER_EXPORT) - 1)

    def never(*args, **kwargs):  # pragma: no cover - must not be reached
        raise AssertionError("an export over the limit must not be imported")

    monkeypatch.setattr("api.endpoints.brewfather_import.import_brewfather_export", never)

    response = _import_brewfather(client, BREWFATHER_EXPORT)

    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(limit)


# --------------------------------------------------------------------------
# supplier product imports (CSV and JSON)
# --------------------------------------------------------------------------

SUPPLIER_CSV = (
    "name,category,price,currency,url,sku\n"
    "Pale Malt,malts,1.50,EUR,https://x.test/pale,SKU1\n"
    "Pils Malt,malts,1.40,EUR,https://x.test/pils,SKU2\n"
).encode()

SUPPLIER_JSON = json.dumps(
    [
        {"name": "Pale Malt", "price": 1.5, "url": "https://x.test/pale", "sku": "SKU1"},
        {"name": "Pils Malt", "price": 1.4, "url": "https://x.test/pils", "sku": "SKU2"},
    ]
).encode()

BOTH_FORMATS = pytest.mark.parametrize(
    "kind,content", [("csv", SUPPLIER_CSV), ("json", SUPPLIER_JSON)]
)


@pytest.fixture()
def supplier_id(db_session):
    supplier = ScrapingSupplier(
        name="Capped Malt Co",
        website_url="https://example.test",
        country_code="SK",
        currency="EUR",
    )
    db_session.add(supplier)
    db_session.commit()
    return supplier.id


def _import_supplier(client, supplier_id, kind, content):
    media = "text/csv" if kind == "csv" else "application/json"
    files = {"file": (f"products.{kind}", io.BytesIO(content), media)}
    return client.post(f"/suppliers/{supplier_id}/import-{kind}", files=files)


def _products(db_session, supplier_id):
    return db_session.query(SupplierProduct).filter_by(supplier_id=supplier_id).count()


@BOTH_FORMATS
def test_supplier_import_at_the_limit_is_imported(
    client, db_session, supplier_id, supplier_import_limit, kind, content
):
    supplier_import_limit(len(content))
    response = _import_supplier(client, supplier_id, kind, content)
    assert response.status_code == 200, response.text
    assert response.json()["imported"] == 2


@BOTH_FORMATS
def test_supplier_import_over_the_limit_is_413(
    client, db_session, supplier_id, supplier_import_limit, kind, content
):
    limit = supplier_import_limit(len(content) - 1)
    response = _import_supplier(client, supplier_id, kind, content)
    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(limit)
    assert _products(db_session, supplier_id) == 0


@BOTH_FORMATS
def test_supplier_import_at_the_row_limit_is_imported(
    client, db_session, supplier_id, supplier_row_limit, kind, content
):
    supplier_row_limit(2)
    response = _import_supplier(client, supplier_id, kind, content)
    assert response.status_code == 200, response.text
    assert _products(db_session, supplier_id) == 2


@BOTH_FORMATS
def test_supplier_import_over_the_row_limit_is_413_and_writes_nothing(
    client, db_session, supplier_id, supplier_row_limit, kind, content
):
    supplier_row_limit(1)
    response = _import_supplier(client, supplier_id, kind, content)
    assert response.status_code == 413
    assert response.json()["detail"] == (
        "Too many rows. One import takes at most 1 products; "
        "split the file and import the parts one at a time."
    )
    assert _products(db_session, supplier_id) == 0


def test_supplier_csv_that_is_not_utf8_is_400(client, supplier_id):
    content = "name,url\nMalz Gr\u00fcn,https://x.test/g\n".encode("latin-1")
    response = _import_supplier(client, supplier_id, "csv", content)
    assert response.status_code == 400
    assert response.json()["detail"] == "The file is not UTF-8 text"


def test_supplier_csv_with_a_byte_order_mark_reads_its_header(client, supplier_id):
    # Excel's "CSV UTF-8" starts with a BOM; it is not part of the first column.
    response = _import_supplier(client, supplier_id, "csv", b"\xef\xbb\xbf" + SUPPLIER_CSV)
    assert response.status_code == 200, response.text
    assert response.json()["imported"] == 2


def test_supplier_json_that_does_not_parse_is_400(client, supplier_id):
    response = _import_supplier(client, supplier_id, "json", b"[{")
    assert response.status_code == 400
    assert response.json()["detail"] == "The file is not valid JSON"


# --------------------------------------------------------------------------
# recipe attachments
# --------------------------------------------------------------------------


@pytest.fixture()
def recipe_upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(recipe_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def recipe_id(db_session):
    recipe = models.Recipes(name="Capped Attachments", version=1, type="All Grain")
    db_session.add(recipe)
    db_session.commit()
    return recipe.id


def _attach_to_recipe(client, recipe_id, content):
    files = {"file": ("photo.jpg", io.BytesIO(content), "image/jpeg")}
    return client.post(f"/recipes/{recipe_id}/attachments", files=files)


def test_recipe_attachment_at_the_limit_is_saved(
    client, recipe_upload_dir, recipe_id, attachment_limit
):
    content = b"j" * (CHUNK_SIZE + 1)
    attachment_limit(len(content))

    response = _attach_to_recipe(client, recipe_id, content)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["file_size"] == len(content)
    assert (recipe_upload_dir / body["file_path"]).read_bytes() == content


def test_recipe_attachment_over_the_limit_is_413_and_leaves_nothing(
    client, db_session, recipe_upload_dir, recipe_id, attachment_limit
):
    content = b"j" * (CHUNK_SIZE * 3)
    limit = attachment_limit(CHUNK_SIZE)

    response = _attach_to_recipe(client, recipe_id, content)

    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(limit)
    assert list(recipe_upload_dir.rglob("*.jpg")) == []
    assert db_session.query(models.RecipeAttachment).count() == 0


# --------------------------------------------------------------------------
# order attachments
# --------------------------------------------------------------------------


@pytest.fixture()
def order_upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(order_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _attach_to_order(client, content):
    files = {"file": ("invoice.pdf", io.BytesIO(content), "application/pdf")}
    return client.post("/inventory/orders/PO-CAP/attachments", files=files)


def test_order_attachment_at_the_limit_is_saved(
    client, order_upload_dir, attachment_limit
):
    content = b"%PDF-1.4 " + b"p" * CHUNK_SIZE
    attachment_limit(len(content))

    response = _attach_to_order(client, content)

    assert response.status_code == 201, response.text
    assert response.json()["file_size"] == len(content)


def test_order_attachment_over_the_limit_is_413_and_leaves_nothing(
    client, db_session, order_upload_dir, attachment_limit
):
    limit = attachment_limit(CHUNK_SIZE)

    response = _attach_to_order(client, b"%PDF-1.4 " + b"p" * (CHUNK_SIZE * 3))

    assert response.status_code == 413
    # Not the old "max 50 MB", which was never the limit.
    assert response.json()["detail"] == _too_large(limit)
    assert list(order_upload_dir.rglob("*.pdf")) == []
    assert db_session.query(models.OrderAttachment).count() == 0


# --------------------------------------------------------------------------
# the whole-body cap, before the form is parsed
# --------------------------------------------------------------------------


@pytest.fixture()
def small_limits(xml_limit, attachment_limit, brewfather_limit, supplier_import_limit):
    """1 KB and 2 KB, so the body cap is 2 KB + FORM_OVERHEAD."""
    xml_limit(1024)
    attachment_limit(2048)
    brewfather_limit(1024)
    supplier_import_limit(1024)
    return 2048 + FORM_OVERHEAD


@pytest.fixture()
def handler_never_runs(monkeypatch):
    """Fail the test if the import handler's read is ever reached."""

    async def refuse(*args, **kwargs):
        raise AssertionError("the body should have been refused before the handler")

    monkeypatch.setattr("api.endpoints.references.read_upload_capped", refuse)


_MULTIPART = "multipart/form-data; boundary=capboundary"


def test_body_over_the_cap_is_refused_from_its_content_length(
    client, small_limits, handler_never_runs
):
    response = client.post(
        "/references/import",
        content=b"x" * (small_limits + 1),
        headers={"content-type": _MULTIPART},
    )
    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(2048)


def test_chunked_body_over_the_cap_is_cut_off(
    client, small_limits, handler_never_runs
):
    """No Content-Length: the bytes are counted as they arrive."""

    def body():
        for _ in range(small_limits // CHUNK_SIZE + 2):
            yield b"x" * CHUNK_SIZE

    response = client.post(
        "/references/import", content=body(), headers={"content-type": _MULTIPART}
    )
    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(2048)


def test_multipart_body_under_the_cap_reaches_the_handler(
    client, small_limits, no_favicon_fetch
):
    """An upload under the cap whose file is over its own limit is the
    handler's 413, which names the XML limit, not the body cap."""
    response = _import_references(client, b"<references/>" + b" " * 2000)
    assert response.status_code == 413
    assert response.json()["detail"] == _too_large(1024)


def test_a_json_body_is_not_held_to_the_multipart_cap(
    client, small_limits, json_limit, no_favicon_fetch
):
    """A JSON body has its own cap (#554): past the multipart one is fine."""
    json_limit(small_limits * 2)
    response = client.post(
        "/references", json={"name": "n" * (small_limits + 10), "url": "http://x"}
    )
    assert response.status_code == 201, response.text


def test_body_cap_follows_the_largest_import_limit(
    client, small_limits, brewfather_limit
):
    """Raising one import's limit raises the body cap with it, so the
    middleware never refuses what that endpoint would take."""
    brewfather_limit(small_limits * 2)
    padded = BREWFATHER_EXPORT[:-1] + b" " * (small_limits + 10) + b"}"
    response = _import_brewfather(client, padded)
    assert response.status_code == 200, response.text


def test_the_middleware_is_registered():
    from main import app

    assert any(
        m.cls is upload_limits.UploadBodyLimitMiddleware for m in app.user_middleware
    )


# --------------------------------------------------------------------------
# the JSON body cap (#554)
# --------------------------------------------------------------------------


def _body_too_large(limit):
    return f"Request too large. The maximum size is {limit / (1024 * 1024):g} MB."


def _reference_json(size):
    """A reference create body of exactly ``size`` bytes."""
    empty = json.dumps({"name": "", "url": "http://x"}).encode()
    return json.dumps({"name": "n" * (size - len(empty)), "url": "http://x"}).encode()


def _in_pieces(content, size=1000):
    """``content`` as a generator: sent chunked, with no Content-Length."""
    for start in range(0, len(content), size):
        yield content[start:start + size]


_JSON = {"content-type": "application/json"}


def test_json_body_over_the_cap_is_refused_from_its_content_length(
    client, db_session, json_limit, no_favicon_fetch
):
    limit = json_limit(1024)
    response = client.post("/references", content=_reference_json(1025), headers=_JSON)
    assert response.status_code == 413
    assert response.json()["detail"] == _body_too_large(limit)
    assert db_session.query(models.References).count() == 0


def test_chunked_json_body_over_the_cap_is_cut_off(
    client, db_session, json_limit, no_favicon_fetch
):
    """No Content-Length: the bytes are counted as they arrive."""
    limit = json_limit(4 * 1024)
    response = client.post(
        "/references", content=_in_pieces(_reference_json(limit + 1)), headers=_JSON
    )
    assert response.status_code == 413
    assert response.json()["detail"] == _body_too_large(limit)
    assert db_session.query(models.References).count() == 0


def test_json_body_at_the_cap_reaches_the_handler(
    client, json_limit, no_favicon_fetch
):
    limit = json_limit(1024)
    response = client.post("/references", content=_reference_json(limit), headers=_JSON)
    assert response.status_code == 201, response.text


def test_chunked_json_body_under_the_cap_reaches_the_handler(
    client, json_limit, no_favicon_fetch
):
    json_limit(4 * 1024)
    response = client.post(
        "/references", content=_in_pieces(_reference_json(3000)), headers=_JSON
    )
    assert response.status_code == 201, response.text


def _big_recipe():
    """58 ingredients, each with a note: ~42 KB, bigger than any real recipe."""
    note = "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 10
    return {
        "name": "Fifty-eight ingredients",
        "version": 1,
        "type": "All Grain",
        "batch_size": 20.0,
        "notes": note * 4,
        "fermentables": [
            {"name": f"Malt {i}", "amount": 4.5, "type": "Grain", "notes": note}
            for i in range(15)
        ],
        "hops": [
            {
                "name": f"Hop {i}",
                "amount": 25.0,
                "alpha": 12.5,
                "use": "Boil",
                "time": 60,
                "notes": note,
            }
            for i in range(25)
        ],
        "yeasts": [
            {"name": f"Yeast {i}", "type": "Ale", "form": "Dry", "notes": note}
            for i in range(3)
        ],
        "miscs": [
            {
                "name": f"Misc {i}",
                "type": "Fining",
                "use": "Boil",
                "amount": 5.0,
                "time": 15,
                "notes": note,
            }
            for i in range(15)
        ],
    }


def test_the_default_cap_takes_a_far_bigger_recipe_than_anyone_writes(client):
    body = _big_recipe()
    assert 30_000 < len(json.dumps(body)) < settings.MAX_JSON_BODY_SIZE // 10
    created = client.post("/recipes", json=body)
    assert created.status_code == 201, created.text
    recipe_id = created.json()["id"]
    assert client.get(f"/recipes/{recipe_id}").status_code == 200
    patched = client.patch(f"/recipes/{recipe_id}", json={"notes": "n" * 100_000})
    assert patched.status_code == 200, patched.text


def _styles(size):
    """A beer-style bulk import body of at least ``size`` bytes."""
    styles = []
    while len(json.dumps({"styles": styles, "source_name": "Big"})) < size:
        styles.append({"name": f"Style {len(styles)}", "overall_impression": "x" * 500})
    return {"styles": styles, "source_name": "Big"}


def test_the_beer_style_bulk_import_takes_more_than_the_json_cap(
    client, json_limit, bulk_json_limit
):
    json_limit(1024)
    bulk_json_limit(64 * 1024)
    body = _styles(8 * 1024)
    response = client.post("/beer-styles/bulk-import", json=body)
    assert response.status_code == 200, response.text


def test_the_beer_style_bulk_import_has_a_cap_of_its_own(
    client, json_limit, bulk_json_limit
):
    json_limit(1024)
    limit = bulk_json_limit(4 * 1024)
    response = client.post("/beer-styles/bulk-import", json=_styles(limit + 1))
    assert response.status_code == 413
    assert response.json()["detail"] == _body_too_large(limit)


def _substitutes(size):
    """An ingredient-substitute bulk import body of at least ``size`` bytes."""
    groups = []
    while len(json.dumps({"groups": groups})) < size:
        groups.append(
            {
                "name": f"Group {len(groups)}",
                "description": "x" * 300,
                "entries": [{"name": "Pils", "manufacturer": f"M{len(groups)}"}],
            }
        )
    return {"groups": groups}


def test_the_substitute_bulk_import_takes_more_than_the_json_cap(
    client, json_limit, bulk_json_limit
):
    json_limit(1024)
    bulk_json_limit(64 * 1024)
    response = client.post("/substitutes/bulk-import", json=_substitutes(8 * 1024))
    assert response.status_code == 200, response.text


def test_the_substitute_bulk_import_has_a_cap_of_its_own(
    client, json_limit, bulk_json_limit
):
    json_limit(1024)
    limit = bulk_json_limit(4 * 1024)
    response = client.post("/substitutes/bulk-import", json=_substitutes(limit + 1))
    assert response.status_code == 413
    assert response.json()["detail"] == _body_too_large(limit)


def _photo_url(image_bytes):
    """What the recipe page sends for a photo of ``image_bytes`` bytes."""
    encoded = base64.b64encode(b"\xff" * image_bytes).decode()
    return "data:image/jpeg;base64," + encoded


def test_a_recipe_photo_as_large_as_an_attachment_is_saved(
    client, recipe_id, json_limit, attachment_limit
):
    """The recipe page sends its photo as a data: URL in a JSON PATCH."""
    json_limit(1024)
    limit = attachment_limit(6 * 1024)
    response = client.patch(f"/recipes/{recipe_id}", json={"image_url": _photo_url(limit)})
    assert response.status_code == 200, response.text
    assert response.json()["image_url"] == _photo_url(limit)


def test_a_recipe_photo_past_the_attachment_limit_is_413(
    client, recipe_id, json_limit, attachment_limit
):
    json_limit(1024)
    attachment_limit(6 * 1024)
    response = client.patch(
        f"/recipes/{recipe_id}", json={"image_url": _photo_url(8 * 1024)}
    )
    assert response.status_code == 413
    assert response.json()["detail"] == _body_too_large(
        upload_limits.recipe_write_json_limit()
    )


def test_the_recipe_photo_room_is_only_on_the_recipe_write(
    client, json_limit, attachment_limit, no_favicon_fetch
):
    """Neither a recipe create nor another route gets it."""
    limit = json_limit(1024)
    attachment_limit(6 * 1024)
    for response in (
        client.post(
            "/recipes",
            json={"name": "Photo", "version": 1, "image_url": _photo_url(3 * 1024)},
        ),
        client.post("/references", json={"name": "n" * 3000, "url": "http://x"}),
    ):
        assert response.status_code == 413
        assert response.json()["detail"] == _body_too_large(limit)


@pytest.mark.parametrize(
    ("method", "path", "limit"),
    [
        ("POST", "/api/beer-styles/bulk-import", "bulk"),
        ("POST", "/api/substitutes/bulk-import", "bulk"),
        ("PUT", "/api/recipes/12", "recipe"),
        ("PATCH", "/api/recipes/12/", "recipe"),
        ("GET", "/api/beer-styles/bulk-import", "json"),
        ("POST", "/api/recipes", "json"),
        ("POST", "/api/recipes/12", "json"),
        ("PUT", "/api/recipes/12/ingredients/hops/3/link", "json"),
        ("POST", "/api/beer-styles/bulk-import/extra", "json"),
    ],
)
def test_json_body_limit_per_route(method, path, limit):
    expected = {
        "bulk": upload_limits.bulk_import_json_limit(),
        "recipe": upload_limits.recipe_write_json_limit(),
        "json": upload_limits.json_default_limit(),
    }[limit]
    assert upload_limits.json_body_limit(method, path) == expected


def test_the_recipe_write_limit_fits_a_base64_attachment(attachment_limit, json_limit):
    attachment_limit(3000)
    json_limit(100)
    # 3000 bytes are 4000 base64 characters, plus the ordinary JSON cap.
    assert upload_limits.recipe_write_json_limit() == 4100


def test_a_tiny_json_cap_leaves_file_uploads_alone(
    client, recipe_upload_dir, recipe_id, attachment_limit, json_limit
):
    """Multipart bodies are held to the upload caps, never the JSON one --
    sent with a Content-Length or streamed chunked."""
    json_limit(16)
    content = b"j" * (CHUNK_SIZE * 2 + 1)
    attachment_limit(len(content))

    def streamed():
        yield b"--capboundary\r\n"
        yield (
            b'Content-Disposition: form-data; name="file"; filename="p.jpg"\r\n'
            b"Content-Type: image/jpeg\r\n\r\n"
        )
        yield from _in_pieces(content, CHUNK_SIZE)
        yield b"\r\n--capboundary--\r\n"

    response = client.post(
        f"/recipes/{recipe_id}/attachments",
        content=streamed(),
        headers={"content-type": _MULTIPART},
    )
    assert response.status_code == 201, response.text
    assert response.json()["file_size"] == len(content)
    assert _attach_to_recipe(client, recipe_id, content).status_code == 201


def test_requests_without_a_body_are_untouched(client, json_limit):
    json_limit(1)
    assert client.get("/recipes").status_code == 200
    assert client.get("/upload-limits").status_code == 200


# --------------------------------------------------------------------------
# GET /upload-limits
# --------------------------------------------------------------------------


def test_upload_limits_are_the_enforced_ones(client):
    assert client.get("/upload-limits").json() == {
        "attachment": settings.MAX_UPLOAD_SIZE,
        "xml_import": settings.MAX_XML_UPLOAD_SIZE,
        "brewfather_import": settings.MAX_BREWFATHER_UPLOAD_SIZE,
        "supplier_import": settings.MAX_SUPPLIER_IMPORT_SIZE,
        "supplier_import_rows": settings.MAX_SUPPLIER_IMPORT_ROWS,
        "json_body": settings.MAX_JSON_BODY_SIZE,
        "bulk_import_json": settings.MAX_BULK_IMPORT_JSON_SIZE,
    }


def test_upload_limits_follow_an_override(client, brewfather_limit, xml_limit, json_limit):
    brewfather_limit(123)
    xml_limit(456)
    json_limit(789_000)
    body = client.get("/upload-limits").json()
    assert body["brewfather_import"] == 123
    assert body["xml_import"] == 456
    assert body["json_body"] == 789_000
