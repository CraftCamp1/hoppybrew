"""What plugins add, as the API serves it (modules/plugins.py, api/plugin_mount.py).

- ``GET /api/suppliers/scraper-types`` lists the built-in scraper types and a
  plugin's, with label, default configuration and hosts: the supplier page's
  "Scraper type" list is filled from it.
- ``GET /api/plugins`` says which plugins loaded and which were skipped.
- ``/health`` says "degraded" when a plugin was skipped, without naming it
  (the endpoint is public).
- A plugin's router is served under ``/api/plugins/<name>``, behind the guard
  it asked for; a background task starts and stops with the app, and one that
  fails to start is logged and left out.
"""

import asyncio
import logging
import shutil
import sys
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

import config
from api import plugin_mount
from modules import plugins
from Services.Scrapers.catalogue_base import CatalogueScraper

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"


class _Shop(CatalogueScraper):
    scraper_type = "made_up_shop"
    display_name = "A Made-up Shop"
    default_base_url = "https://made-up.example.com"
    default_delay_seconds = 7


@pytest.fixture
def registry_with_plugin(monkeypatch):
    monkeypatch.setattr(plugins, "_entry_points", lambda: [])
    registry = plugins.load_plugins(plugins_dir=None)
    staging = plugins.PluginRegistry(source="made_up")
    staging.add_scraper(_Shop, hosts=["made-up.example.com"])
    registry._merge(staging)
    registry.loaded.append(plugins.PluginRecord(name="made_up", origin="test"))
    registry.failed.append(plugins.PluginRecord(name="broken", origin="test", error="RuntimeError: no"))
    previous = plugins._REGISTRY
    plugins.set_registry(registry)
    yield registry
    plugins.set_registry(previous)


def test_scraper_types_lists_the_built_ins(client):
    response = client.get("/suppliers/scraper-types")
    assert response.status_code == 200
    body = response.json()
    assert body, "the built-in scraper types are listed"
    assert {t["source"] for t in body} == {"built-in"}
    for entry in body:
        assert set(entry) == {"name", "label", "kind", "default_config", "hosts", "source"}
        assert entry["kind"] in ("catalogue", "page")
        assert "rate_limit_seconds" in entry["default_config"]


def test_scraper_types_include_a_plugins(client, registry_with_plugin):
    body = client.get("/suppliers/scraper-types").json()
    [made_up] = [t for t in body if t["name"] == "made_up_shop"]
    assert made_up == {
        "name": "made_up_shop",
        "label": "A Made-up Shop",
        "kind": "catalogue",
        "default_config": {"base_url": "https://made-up.example.com", "rate_limit_seconds": 7},
        "hosts": ["made-up.example.com"],
        "source": "made_up",
    }


def test_scraper_types_is_not_taken_for_a_supplier_id(root_client):
    """``/suppliers/{supplier_id}`` must not answer it with a 422."""
    assert root_client.get("/api/suppliers/scraper-types").status_code == 200


def test_plugins_lists_loaded_and_skipped(client, registry_with_plugin):
    assert client.get("/plugins").json() == {
        "loaded": [{"name": "made_up", "origin": "test", "error": None}],
        "failed": [{"name": "broken", "origin": "test", "error": "RuntimeError: no"}],
    }


def test_health_is_degraded_without_naming_the_plugin(client, monkeypatch):
    monkeypatch.setattr(client.app.state, "plugins_failed", ["secret_plugin"], raising=False)
    body = client.get("/health").json()
    assert body["status"] == "degraded"
    assert "1 plugin" in body["detail"]
    assert "secret_plugin" not in body["detail"]


def test_health_is_ok_when_every_plugin_loaded(client, monkeypatch):
    monkeypatch.setattr(client.app.state, "plugins_failed", [], raising=False)
    assert client.get("/health").json()["status"] == "ok"


@pytest.fixture
def plugin_dir_registry(tmp_path, monkeypatch):
    path_before = list(sys.path)
    modules_before = set(sys.modules)
    monkeypatch.setattr(plugins, "_entry_points", lambda: [])
    shutil.copytree(FIXTURES / "hb_test_good", tmp_path / "hb_test_good")
    yield plugins.load_plugins(plugins_dir=tmp_path)
    sys.path[:] = path_before
    for name in set(sys.modules) - modules_before:
        if name.startswith("hb_test_"):
            del sys.modules[name]


def test_a_plugin_router_is_served_under_its_name_behind_its_guard(plugin_dir_registry, monkeypatch):
    app = FastAPI()
    assert plugin_mount.mount_plugin_routers(app, plugin_dir_registry) == ["/api/plugins/hb_test_good/fake"]
    # Mounting again (a second lifespan in the same process) adds nothing.
    assert plugin_mount.mount_plugin_routers(app, plugin_dir_registry) == []

    client = TestClient(app)
    assert client.get("/api/plugins/hb_test_good/fake/ping").json() == {"pong": True}
    [route] = [r for r in app.routes if getattr(r, "path", "") == "/api/plugins/hb_test_good/fake/ping"]
    assert [d.dependency for d in route.dependencies] == [plugin_mount.require_active_user]

    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    assert client.get("/api/plugins/hb_test_good/fake/ping").status_code == 401


def test_background_tasks_start_and_stop(plugin_dir_registry):
    module = sys.modules["hb_test_good.plugin"]
    module.STARTED.clear()
    module.STOPPED.clear()

    async def run():
        started = await plugin_mount.start_plugin_tasks(plugin_dir_registry)
        assert module.STARTED == [True]
        await plugin_mount.stop_plugin_tasks(started)

    asyncio.run(run())
    assert module.STOPPED == ["handle"]


def test_a_task_that_fails_to_start_is_left_out(caplog):
    registry = plugins.PluginRegistry(source="flaky")

    def boom():
        raise RuntimeError("cannot start")

    async def forever():
        await asyncio.sleep(3600)

    registry.add_background_task(boom, name="boom")
    registry.add_background_task(lambda: asyncio.get_running_loop().create_task(forever()), name="loop")

    async def run():
        with caplog.at_level(logging.ERROR, logger=plugin_mount.logger.name):
            started = await plugin_mount.start_plugin_tasks(registry)
        assert [t.name for t, _ in started] == ["loop"]
        handle = started[0][1]
        await plugin_mount.stop_plugin_tasks(started)
        assert handle.cancelled()

    asyncio.run(run())
    assert any("boom" in r.getMessage() for r in caplog.records)


def test_a_failing_router_include_is_logged_not_raised(caplog):
    registry = plugins.PluginRegistry(source="bad_router")
    registry.add_router(object(), prefix="/x", access="write")  # not a router
    app = FastAPI()
    with caplog.at_level(logging.ERROR, logger=plugin_mount.logger.name):
        assert plugin_mount.mount_plugin_routers(app, registry) == []
    assert any("bad_router" in r.getMessage() for r in caplog.records)


def test_the_lifespan_loads_plugins(client):
    """The ``client`` fixture ran the lifespan; it recorded the skipped ones."""
    assert client.app.state.plugins_failed == []


def test_an_empty_router_is_fine():
    registry = plugins.PluginRegistry(source="empty")
    registry.add_router(APIRouter(), access="read")
    app = FastAPI()
    assert plugin_mount.mount_plugin_routers(app, registry, api_prefix="/api") == ["/api/plugins/empty"]
