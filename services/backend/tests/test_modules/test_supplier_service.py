"""The supplier service, called directly: no ``TestClient`` (#313).

``test_supplier_import.py``, ``test_upload_size_limits.py`` and the product
backend tests prove the ``/suppliers`` routes still answer the same; these pin
the service functions themselves: the refusals and their details, the filters,
the scraper configuration, the checks before a scrape and the scrape on its
own session, the scraper log, and the import parsing.
"""

import json
from datetime import datetime, timezone

import pytest

import Database.Models as models
import Database.Schemas.supplier_schemas as schemas
from modules import supplier_service as svc
from modules.supplier_service import (
    InvalidImportFile,
    NoActiveScraperConfig,
    ScraperConfigExists,
    ScraperConfigNotFound,
    SupplierError,
    SupplierInactive,
    SupplierNameTaken,
    SupplierNotFound,
    TooManyImportRows,
)


def _supplier(db, name="Malt Co", **fields):
    data = {"website_url": "https://malt.example", "country_code": "DK"}
    data.update(fields)
    return svc.create_supplier(
        db, schemas.ScrapingSupplierCreate(name=name, **data)
    )


def _config(db, path_supplier_id, **fields):
    data = {
        "supplier_id": path_supplier_id,
        "scraper_type": "generic",
        "base_url": "https://malt.example/shop",
    }
    data.update(fields)
    return svc.create_scraper_config(
        db, path_supplier_id, schemas.ScraperConfigCreate(**data)
    )


# --------------------------------------------------------------------------
# Refusals
# --------------------------------------------------------------------------


def test_not_found_errors_carry_the_old_detail(db_session):
    calls = (
        lambda: svc.get_supplier(db_session, 999),
        lambda: svc.update_supplier(
            db_session, 999, schemas.ScrapingSupplierUpdate(notes="x")),
        lambda: svc.delete_supplier(db_session, 999),
        lambda: svc.get_scrape_target(db_session, 999),
        lambda: _config(db_session, 999),
    )
    for call in calls:
        with pytest.raises(SupplierNotFound) as exc:
            call()
        assert exc.value.detail == "Supplier 999 not found"
        assert isinstance(exc.value, SupplierError)

    # The import routes have always said it without the id.
    with pytest.raises(SupplierNotFound) as exc:
        svc.get_import_supplier(db_session, 999)
    assert exc.value.detail == "Supplier not found"

    for call in (
        lambda: svc.get_scraper_config(db_session, 999),
        lambda: svc.update_scraper_config(
            db_session, 999, schemas.ScraperConfigUpdate(notes="x")),
    ):
        with pytest.raises(ScraperConfigNotFound) as exc:
            call()
        assert exc.value.detail == (
            "Scraper configuration not found for supplier 999"
        )

    # Nothing was written by a refused scraper config.
    assert db_session.query(models.ScraperConfiguration).count() == 0


def test_a_taken_name_is_refused_before_anything_is_written(db_session):
    _supplier(db_session)

    with pytest.raises(SupplierNameTaken) as exc:
        _supplier(db_session)
    assert exc.value.detail == "Supplier with name 'Malt Co' already exists"
    assert db_session.query(models.ScrapingSupplier).count() == 1


def test_a_rename_onto_a_taken_name_is_refused_and_changes_nothing(db_session):
    _supplier(db_session, "Example Homebrew Shop")
    other = _supplier(db_session, "Other Example Shop")

    with pytest.raises(SupplierNameTaken) as exc:
        svc.update_supplier(
            db_session, other.id,
            schemas.ScrapingSupplierUpdate(name="Example Homebrew Shop", notes="x"))
    assert exc.value.detail == "Supplier with name 'Example Homebrew Shop' already exists"

    db_session.expire_all()
    kept = svc.get_supplier(db_session, other.id)
    assert (kept.name, kept.notes) == ("Other Example Shop", None)

    # Its own name is not "taken".
    same = svc.update_supplier(
        db_session, other.id, schemas.ScrapingSupplierUpdate(name="Other Example Shop"))
    assert same.name == "Other Example Shop"


def test_the_country_code_is_stored_trimmed_and_upper_case(db_session):
    supplier = _supplier(db_session, country_code=" dk")
    assert supplier.country_code == "DK"

    updated = svc.update_supplier(
        db_session, supplier.id, schemas.ScrapingSupplierUpdate(country_code="cz"))
    assert updated.country_code == "CZ"


# --------------------------------------------------------------------------
# Supplier CRUD
# --------------------------------------------------------------------------


def test_list_filters_and_counts_before_the_page(db_session):
    _supplier(db_session, "A", country_code="DK")
    _supplier(db_session, "B", country_code="CZ", is_active=False)
    _supplier(db_session, "C", country_code="CZ")

    suppliers, total = svc.list_suppliers(db_session)
    assert total == 3 and [s.name for s in suppliers] == ["A", "B", "C"]

    suppliers, total = svc.list_suppliers(db_session, is_active=False)
    assert (total, [s.name for s in suppliers]) == (1, ["B"])

    # The country code is matched without regard to case.
    suppliers, total = svc.list_suppliers(db_session, country_code="cz")
    assert (total, [s.name for s in suppliers]) == (2, ["B", "C"])

    suppliers, total = svc.list_suppliers(db_session, skip=1, limit=1)
    assert (total, [s.name for s in suppliers]) == (3, ["B"])

    # Rows written before codes were upper-cased on write still match.
    db_session.add(models.ScrapingSupplier(
        name="D", website_url="https://d.example", country_code="cz"))
    db_session.commit()
    suppliers, total = svc.list_suppliers(db_session, country_code="CZ")
    assert (total, [s.name for s in suppliers]) == (3, ["B", "C", "D"])
    _, total = svc.list_suppliers(db_session)
    assert total == 4


def test_update_touches_only_the_fields_sent_and_stamps_updated_at(db_session):
    supplier = _supplier(db_session, notes="keep", currency="EUR")
    before = supplier.updated_at

    updated = svc.update_supplier(
        db_session, supplier.id, schemas.ScrapingSupplierUpdate(currency="DKK")
    )

    assert updated.currency == "DKK"
    assert updated.notes == "keep"
    assert updated.updated_at >= before


def test_delete_removes_the_supplier(db_session):
    supplier = _supplier(db_session)

    assert svc.delete_supplier(db_session, supplier.id) is None
    assert db_session.query(models.ScrapingSupplier).count() == 0


# --------------------------------------------------------------------------
# Scraper configuration
# --------------------------------------------------------------------------


def test_scraper_config_belongs_to_the_supplier_in_the_path(db_session):
    supplier = _supplier(db_session)
    other = _supplier(db_session, "Other")

    config = _config(db_session, supplier.id, supplier_id=other.id)

    assert config.supplier_id == supplier.id
    assert svc.get_scraper_config(db_session, supplier.id) is config


def test_a_second_scraper_config_is_refused(db_session):
    supplier = _supplier(db_session)
    _config(db_session, supplier.id)

    with pytest.raises(ScraperConfigExists) as exc:
        _config(db_session, supplier.id)
    assert exc.value.detail == (
        f"Scraper configuration already exists for supplier {supplier.id}"
    )
    assert db_session.query(models.ScraperConfiguration).count() == 1


def test_update_scraper_config_is_partial(db_session):
    supplier = _supplier(db_session)
    _config(db_session, supplier.id, notes="first", rate_limit_seconds=5)

    config = svc.update_scraper_config(
        db_session, supplier.id, schemas.ScraperConfigUpdate(notes="second")
    )

    assert config.notes == "second"
    assert config.rate_limit_seconds == 5


# --------------------------------------------------------------------------
# Scraping
# --------------------------------------------------------------------------


def test_a_scrape_needs_an_active_supplier_and_an_active_config(db_session):
    inactive = _supplier(db_session, "Asleep", is_active=False)
    with pytest.raises(SupplierInactive) as exc:
        svc.get_scrape_target(db_session, inactive.id)
    assert exc.value.detail == "Supplier Asleep is not active"

    supplier = _supplier(db_session)
    with pytest.raises(NoActiveScraperConfig) as exc:
        svc.get_scrape_target(db_session, supplier.id)
    assert exc.value.detail == (
        f"No active scraper configuration found for supplier {supplier.id}"
    )

    _config(db_session, supplier.id, is_active=False)
    with pytest.raises(NoActiveScraperConfig):
        svc.get_scrape_target(db_session, supplier.id)

    svc.update_scraper_config(
        db_session, supplier.id, schemas.ScraperConfigUpdate(is_active=True)
    )
    assert svc.get_scrape_target(db_session, supplier.id) is supplier


class _FakeOrchestrator:
    calls = []
    fail = False

    def __init__(self, session):
        self.session = session

    def scrape_supplier(self, **kwargs):
        type(self).calls.append((self.session, kwargs))
        if type(self).fail:
            raise RuntimeError("site down")
        return {"ok": True}


class _FakeSession:
    closed = False

    def close(self):
        self.closed = True


def test_run_scrape_uses_its_own_session_and_closes_it(monkeypatch):
    session = _FakeSession()
    monkeypatch.setattr(svc, "ScraperOrchestrator", _FakeOrchestrator)
    monkeypatch.setattr(svc, "get_session_local", lambda: (lambda: session))
    _FakeOrchestrator.calls = []
    _FakeOrchestrator.fail = False

    svc.run_scrape(7, 2, ["malt"], False)

    assert _FakeOrchestrator.calls == [(session, {
        "supplier_id": 7,
        "max_pages": 2,
        "categories": ["malt"],
        "fetch_details": False,
        "triggered_by": "manual_api",
    })]
    assert session.closed


def test_a_failed_scrape_is_logged_not_raised(monkeypatch):
    session = _FakeSession()
    monkeypatch.setattr(svc, "ScraperOrchestrator", _FakeOrchestrator)
    monkeypatch.setattr(svc, "get_session_local", lambda: (lambda: session))
    _FakeOrchestrator.fail = True

    try:
        svc.run_scrape(7, None, None, True)
    finally:
        _FakeOrchestrator.fail = False

    assert session.closed


def test_scraper_logs_newest_first_with_null_fields_filled(db_session):
    supplier = _supplier(db_session)
    other = _supplier(db_session, "Other")
    for day, errors, by in ((1, None, None), (3, [{"m": "x"}], "cron"), (2, None, "manual")):
        db_session.add(models.ScraperLog(
            supplier_id=supplier.id,
            status=f"day {day}",
            errors=errors,
            triggered_by=by,
            started_at=datetime(2026, 1, day, tzinfo=timezone.utc),
        ))
    db_session.add(models.ScraperLog(
        supplier_id=other.id, status="other",
        started_at=datetime(2026, 1, 9, tzinfo=timezone.utc),
    ))
    db_session.commit()

    logs = svc.list_scraper_logs(db_session, supplier.id)

    assert [log.status for log in logs] == ["day 3", "day 2", "day 1"]
    assert logs[0].errors == [{"m": "x"}]
    # Older rows with NULL errors / triggered_by still fit the schema.
    assert logs[2].errors == [] and logs[2].triggered_by == "manual"
    assert all(isinstance(log, schemas.ScraperLog) for log in logs)
    assert [log.status for log in svc.list_scraper_logs(db_session, supplier.id, 1)] == ["day 3"]


# --------------------------------------------------------------------------
# Import parsing
# --------------------------------------------------------------------------


def test_decode_upload_takes_utf8_with_or_without_a_bom():
    assert svc.decode_upload("Malz".encode("utf-8")) == "Malz"
    assert svc.decode_upload("﻿Malz".encode("utf-8")) == "Malz"
    with pytest.raises(InvalidImportFile) as exc:
        svc.decode_upload(b"\xff\xfe\x00")
    assert exc.value.detail == "The file is not UTF-8 text"


def test_parse_csv_rows_normalizes_each_row():
    content = (
        "name,url,sku,price,currency,category,description,supplier,country\n"
        "Pils, https://m.example/p ,P1,\"1,50\",EUR,malt,Light,Weyermann,DE\n"
        "Odd,,,abc,,,,,\n"
    ).encode("utf-8")

    rows = svc.parse_csv_rows(content, max_rows=10)

    assert rows[0] == {
        "name": "Pils",
        "url": "https://m.example/p",
        "sku": "P1",
        "price": 1.5,
        "currency": "EUR",
        "category": "malt",
        "image_url": "",
        "manufacturer": "",
        "extra_data": {
            "specs": "Light",
            "source_supplier": "Weyermann",
            "source_country": "DE",
        },
        "in_stock": True,
    }
    # An unreadable price is no price; no extras is None, not {}.
    assert rows[1]["price"] is None
    assert rows[1]["extra_data"] is None


def test_parse_csv_rows_accepts_product_url_and_external_id():
    content = b"name,product_url,external_product_id\nX,https://x.example,E9\n"
    [row] = svc.parse_csv_rows(content, max_rows=10)
    assert (row["url"], row["sku"]) == ("https://x.example", "E9")


def test_parse_csv_rows_stops_at_the_row_cap():
    content = b"name,url\na,u1\nb,u2\nc,u3\n"

    assert len(svc.parse_csv_rows(content, max_rows=3)) == 3
    with pytest.raises(TooManyImportRows) as exc:
        svc.parse_csv_rows(content, max_rows=2)
    assert exc.value.limit == 2


def test_parse_csv_rows_refuses_a_broken_csv():
    # A field past the csv module's field size limit is a csv.Error.
    content = b'name,url\n"' + b"a" * 200_000 + b'",u\n'
    with pytest.raises(InvalidImportFile) as exc:
        svc.parse_csv_rows(content, max_rows=10)
    assert exc.value.detail.startswith("The file is not a valid CSV: ")


def test_parse_json_products_takes_a_list_or_a_products_object():
    rows = [{"name": "a"}, "b"]
    assert svc.parse_json_products(json.dumps(rows).encode(), 10) == rows
    assert svc.parse_json_products(
        json.dumps({"products": rows}).encode(), 10) == rows

    for bad, detail in (
        (b"{nope", "The file is not valid JSON"),
        (b'{"items": []}', "Unsupported JSON structure"),
        (b'"text"', "Unsupported JSON structure"),
    ):
        with pytest.raises(InvalidImportFile) as exc:
            svc.parse_json_products(bad, 10)
        assert exc.value.detail == detail

    with pytest.raises(TooManyImportRows) as exc:
        svc.parse_json_products(json.dumps(rows).encode(), 1)
    assert exc.value.limit == 1


def test_normalize_json_row_types_and_currency():
    supplier = models.ScrapingSupplier(currency="dkk")

    assert svc.normalize_json_row("not an object", supplier) is None

    row = svc.normalize_json_row({
        "name": " Hop ", "product_url": "https://h.example", "price": "2,5",
        "in_stock": 0, "stock_quantity": 4, "external_product_id": 12,
    }, supplier)
    assert row["name"] == "Hop"
    assert row["url"] == "https://h.example"
    assert row["sku"] == "12"
    assert row["price"] == 2.5
    # No currency on the row: the supplier's, upper-cased, three letters.
    assert row["currency"] == "DKK"
    assert row["in_stock"] is False
    assert row["stock_quantity"] == 4
    assert row["extra_data"] is None

    assert svc.normalize_json_row({"price": 7}, supplier)["price"] == 7.0
    assert svc.normalize_json_row({"price": [1]}, supplier)["price"] is None
    assert svc.normalize_json_row({"price": "x"}, supplier)["price"] is None
    assert svc.normalize_json_row(
        {"currency": "czkx"}, supplier)["currency"] == "CZK"
    assert svc.normalize_json_row(
        {}, models.ScrapingSupplier(currency=None))["currency"] == "EUR"


def test_import_rows_upserts_and_stamps_last_scraped_at(db_session):
    supplier = _supplier(db_session)
    assert supplier.last_scraped_at is None
    rows = svc.parse_csv_rows(
        b"name,url,price\nPils,https://m.example/p,2\nNoUrl,,\n", max_rows=10
    )

    assert svc.import_rows(db_session, supplier, rows, start=2) == (
        1, 0, ["Row 3: Missing product url"]
    )
    assert supplier.last_scraped_at is not None
    assert svc.import_rows(db_session, supplier, rows, start=2)[:2] == (0, 1)
    assert db_session.query(models.SupplierProduct).count() == 1


def test_import_rows_commits_products_and_stamp_together(db_session, monkeypatch):
    supplier = _supplier(db_session)
    rows = svc.parse_csv_rows(b"name,url\nPils,https://m.example/p\n", max_rows=10)
    commits = []
    real_commit = db_session.commit

    def commit():
        commits.append((
            db_session.query(models.SupplierProduct).count(),
            supplier.last_scraped_at is not None,
        ))
        real_commit()

    monkeypatch.setattr(db_session, "commit", commit)
    svc.import_rows(db_session, supplier, rows, start=2)

    # One commit, holding both the product and the stamp.
    assert commits == [(1, True)]
