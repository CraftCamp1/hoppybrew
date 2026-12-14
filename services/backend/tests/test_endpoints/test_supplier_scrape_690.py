"""The scrape and picture endpoints of #690.

* ``POST /suppliers/scraper-configs/ensure`` gives each shop whose host a
  registered scraper names (a plugin's) that scraper's configuration, once.
* ``POST /suppliers/{id}/scrape`` on one of those shops works without a
  configuration made by hand, and is a 409 while that shop is being scraped.
* ``POST /suppliers/scrape-all`` starts the background run.
* ``GET /supplier-products/{id}/image`` serves the stored picture, and
  nothing outside the products folder, whatever the stored path says.
"""

from pathlib import Path

import pytest

import Database.Models.Suppliers as models
from fixture_shop_transport import png_bytes
from modules import plugins, supplier_service
from Services import scraper_orchestrator
from Services.Scrapers.catalogue_base import CatalogueScraper


class _HopShop(CatalogueScraper):
    scraper_type = "hop_shop"
    display_name = "Hop Shop"
    default_base_url = "https://hops.example"
    default_delay_seconds = 15


class _MaltShop(CatalogueScraper):
    scraper_type = "malt_shop"
    display_name = "Malt Shop"
    default_base_url = "https://malt.example"


# Made-up shops whose scrapers a made-up plugin registers, with their hosts.
SHOPS = [
    ("Hop Shop", "https://www.hops.example/eshop", "hop_shop"),
    ("Malt Shop", "https://malt.example", "malt_shop"),
    ("Malt Shop EU", "https://eu.malt.example", "malt_shop"),
]


@pytest.fixture(autouse=True)
def _shop_plugin(monkeypatch):
    registry = plugins.load_plugins(plugins_dir=None)
    staging = plugins.PluginRegistry(source="made_up_shops")
    staging.add_scraper(_HopShop, hosts=["hops.example"])
    staging.add_scraper(_MaltShop, hosts=["malt.example"])
    registry._merge(staging)
    monkeypatch.setattr(plugins, "_REGISTRY", registry)


def _add_shops(db):
    rows = [
        models.ScrapingSupplier(name=name, website_url=url, country_code="SK", currency="EUR")
        for name, url, _ in SHOPS
    ]
    rows.append(models.ScrapingSupplier(name="Elsewhere", website_url="https://elsewhere.example", country_code="SK"))
    db.add_all(rows)
    db.commit()
    return rows


def test_ensure_creates_each_known_shops_configuration_once(client, db_session):
    _add_shops(db_session)

    first = client.post("/suppliers/scraper-configs/ensure")
    second = client.post("/suppliers/scraper-configs/ensure")

    assert first.status_code == 200
    assert sorted(first.json()["created"]) == sorted(name for name, _, _ in SHOPS)
    assert first.json()["unknown"] == ["Elsewhere"]
    assert second.json()["created"] == []
    configs = {c.supplier.name: c for c in db_session.query(models.ScraperConfiguration).all()}
    assert {name: c.scraper_type for name, c in configs.items()} == {name: t for name, _, t in SHOPS}
    assert configs["Hop Shop"].rate_limit_seconds == 15
    assert all(c.rate_limit_seconds >= 2 for c in configs.values())
    assert configs["Malt Shop"].base_url == "https://malt.example"


def test_ensure_leaves_an_edited_configuration_alone(client, db_session):
    shops = _add_shops(db_session)
    db_session.add(models.ScraperConfiguration(
        supplier_id=shops[1].id, scraper_type="malt_shop", base_url="https://malt.example",
        selectors={}, rate_limit_seconds=9, is_active=False,
    ))
    db_session.commit()

    client.post("/suppliers/scraper-configs/ensure")

    config = db_session.query(models.ScraperConfiguration).filter_by(supplier_id=shops[1].id).one()
    assert config.rate_limit_seconds == 9 and config.is_active is False


def test_scrape_button_works_for_a_known_shop_without_a_configuration(client, db_session, monkeypatch):
    shops = _add_shops(db_session)
    started = []
    monkeypatch.setattr(supplier_service, "run_scrape", lambda *args: started.append(args))

    response = client.post(f"/suppliers/{shops[2].id}/scrape", json={})

    assert response.status_code == 200, response.text
    assert started and started[0][0] == shops[2].id
    config = db_session.query(models.ScraperConfiguration).filter_by(supplier_id=shops[2].id).one()
    assert config.scraper_type == "malt_shop"


def test_unknown_shop_without_a_configuration_is_still_refused(client, db_session):
    shops = _add_shops(db_session)
    response = client.post(f"/suppliers/{shops[-1].id}/scrape", json={})
    assert response.status_code == 400


def test_a_second_scrape_while_one_runs_is_a_409(client, db_session, monkeypatch):
    shops = _add_shops(db_session)
    monkeypatch.setattr(supplier_service, "run_scrape", lambda *args: None)
    scraper_orchestrator._claim(shops[1].id)
    try:
        response = client.post(f"/suppliers/{shops[1].id}/scrape", json={})
    finally:
        scraper_orchestrator._release(shops[1].id)
    assert response.status_code == 409
    assert "already running" in response.json()["detail"]


def test_scrape_all_starts_in_the_background(client, monkeypatch):
    calls = []
    monkeypatch.setattr(supplier_service, "run_scrape_all", lambda: calls.append(True))

    response = client.post("/suppliers/scrape-all")

    assert response.status_code == 202
    assert calls == [True]


# ----------------------------------------------------------------------
# Serving stored pictures
# ----------------------------------------------------------------------


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


def _product(db, local_path, supplier_name="Shop"):
    supplier = models.ScrapingSupplier(name=supplier_name, website_url="https://shop.example", country_code="SK")
    db.add(supplier)
    db.commit()
    product = models.SupplierProduct(
        supplier_id=supplier.id, product_url="https://shop.example/p", name="P",
        image_url="https://shop.example/p.jpg", image_local_path=local_path, product_data={},
    )
    db.add(product)
    db.commit()
    return product


def test_a_stored_picture_is_served_and_listed(client, db_session, upload_dir):
    from modules.product_image_store import store_image_bytes

    relative, _, _ = store_image_bytes(Path(upload_dir), 1, png_bytes(size=(50, 40)))
    product = _product(db_session, relative)

    response = client.get(f"/supplier-products/{product.id}/image")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert response.content[8:12] == b"WEBP"
    listed = client.get(f"/supplier-products/{product.id}").json()
    assert listed["image_local_path"] == relative


@pytest.mark.parametrize("stored_path", [
    "../secret.txt",
    "products/../../secret.txt",
    "/etc/passwd",
    "orders/ref/attachment.pdf",
    "products/1/missing.webp",
    None,
])
def test_no_file_outside_the_products_folder_is_served(client, db_session, upload_dir, stored_path):
    (Path(upload_dir).parent / "secret.txt").write_text("not for you")
    (Path(upload_dir) / "orders" / "ref").mkdir(parents=True)
    (Path(upload_dir) / "orders" / "ref" / "attachment.pdf").write_bytes(b"%PDF-1.4")
    product = _product(db_session, stored_path)

    response = client.get(f"/supplier-products/{product.id}/image")

    assert response.status_code == 404
    assert b"not for you" not in response.content and b"%PDF" not in response.content


def test_a_symlink_out_of_the_products_folder_is_not_followed(client, db_session, upload_dir):
    secret = Path(upload_dir).parent / "secret2.txt"
    secret.write_text("not for you")
    folder = Path(upload_dir) / "products" / "1"
    folder.mkdir(parents=True)
    (folder / "link.webp").symlink_to(secret)
    product = _product(db_session, "products/1/link.webp")

    assert client.get(f"/supplier-products/{product.id}/image").status_code == 404


def test_picture_of_an_unknown_product_is_a_404(client, upload_dir):
    assert client.get("/supplier-products/999999/image").status_code == 404
