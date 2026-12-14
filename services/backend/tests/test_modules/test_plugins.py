"""The backend plugin loader (release phase 2, private add-on mechanism).

A plugin is found two ways: an installed distribution exposing the entry-point
group ``hoppybrew.plugins``, or a package with a ``plugin.py`` in the folder
``HOPPYBREW_PLUGINS_DIR`` names (unset: no folder is read). Each one exposes
``register(registry)`` and adds scrapers, seeds, API routers and background
tasks through it.

What is proved here:

- with nothing configured, only the built-in scrapers are registered;
- a plugin's scraper, seed, router and background task are registered under
  its name, with the scraper's label, hosts and default configuration;
- a plugin that raises, cannot be imported or has no ``register`` is logged at
  ERROR and skipped, its half-made registrations are dropped, and the plugins
  next to it still load;
- a missing plugins folder is logged, not raised;
- entry points load the same way, and a failing one is skipped too;
- a plugin may replace a built-in scraper type (said in the log), but two
  plugins may not claim the same one: the second is refused.
"""

import logging
import shutil
import sys
from pathlib import Path

import pytest

from modules import plugins
from Services.Scrapers.catalogue_base import CatalogueScraper

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"


@pytest.fixture(autouse=True)
def _isolated_imports(monkeypatch):
    """Plugins go on ``sys.path`` and into ``sys.modules``; put both back."""
    path_before = list(sys.path)
    modules_before = set(sys.modules)
    monkeypatch.delenv(plugins.PLUGINS_DIR_ENV, raising=False)
    monkeypatch.setattr(plugins, "_entry_points", lambda: [])
    yield
    sys.path[:] = path_before
    for name in set(sys.modules) - modules_before:
        if name.startswith("hb_test_"):
            del sys.modules[name]


def _plugins_dir(tmp_path, *names):
    for name in names:
        shutil.copytree(FIXTURES / name, tmp_path / name)
    return tmp_path


def test_nothing_configured_means_only_the_built_in_scrapers():
    registry = plugins.load_plugins(plugins_dir=None)
    assert registry.loaded == []
    assert registry.failed == []
    # One generic type, for no shop in particular.
    [generic] = registry.scraper_types()
    assert (generic.name, generic.source, generic.hosts) == ("sitemap_shop", plugins.BUILT_IN, ())
    assert registry.routers == []
    assert registry.background_tasks == []


def test_the_env_var_names_the_folder(tmp_path, monkeypatch):
    monkeypatch.setenv(plugins.PLUGINS_DIR_ENV, str(_plugins_dir(tmp_path, "hb_test_good")))
    registry = plugins.load_plugins()
    assert [p.name for p in registry.loaded] == ["hb_test_good"]


def test_a_plugin_registers_one_of_everything(tmp_path):
    registry = plugins.load_plugins(plugins_dir=_plugins_dir(tmp_path, "hb_test_good"))

    assert [(p.name, p.origin) for p in registry.loaded] == [
        ("hb_test_good", str(tmp_path / "hb_test_good"))
    ]
    fake = registry.scraper_type("fake_shop")
    assert fake.label == "Fake Shop"
    assert fake.kind == "catalogue"
    assert fake.hosts == ("shop.example.com",)
    assert fake.source == "hb_test_good"
    assert fake.default_config == {
        "base_url": "https://shop.example.com",
        "rate_limit_seconds": 5,
    }
    assert registry.scraper_class("fake_shop").__name__ == "FakeShopScraper"
    assert registry.scraper_class("FAKE_SHOP").__name__ == "FakeShopScraper"

    seed = registry.seed("fake_seed")
    assert seed.description == "One fake row"
    assert seed.source == "hb_test_good"
    assert seed.fn(None) == {"seeded": 1}

    [mounted] = registry.routers
    assert (mounted.source, mounted.prefix, mounted.access) == ("hb_test_good", "/fake", "read")
    [task] = registry.background_tasks
    assert (task.name, task.source) == ("fake-task", "hb_test_good")


def test_a_host_finds_its_scraper(tmp_path):
    registry = plugins.load_plugins(plugins_dir=_plugins_dir(tmp_path, "hb_test_good"))
    assert registry.scraper_for_url("https://shop.example.com/cat").name == "fake_shop"
    assert registry.scraper_for_url("https://www.shop.example.com").name == "fake_shop"
    assert registry.scraper_for_url("eu.shop.example.com").name == "fake_shop"
    assert registry.scraper_for_url("https://notshop.example.com") is None
    assert registry.scraper_for_url(None) is None


def test_a_plugin_that_raises_is_logged_and_skipped(tmp_path, caplog):
    folder = _plugins_dir(tmp_path, "hb_test_broken", "hb_test_good")
    with caplog.at_level(logging.ERROR, logger=plugins.logger.name):
        registry = plugins.load_plugins(plugins_dir=folder)

    assert [p.name for p in registry.loaded] == ["hb_test_good"]
    assert [(p.name, "the plugin broke while registering" in p.error) for p in registry.failed] == [
        ("hb_test_broken", True)
    ]
    # What it registered before it raised is not kept.
    assert registry.scraper_type("half_shop") is None
    assert any(
        r.levelno == logging.ERROR and "hb_test_broken" in r.getMessage() for r in caplog.records
    )


@pytest.mark.parametrize("name", ["hb_test_import_error", "hb_test_no_register"])
def test_a_plugin_that_cannot_load_is_skipped(tmp_path, name, caplog):
    with caplog.at_level(logging.ERROR, logger=plugins.logger.name):
        registry = plugins.load_plugins(plugins_dir=_plugins_dir(tmp_path, name, "hb_test_good"))
    assert [p.name for p in registry.failed] == [name]
    assert [p.name for p in registry.loaded] == ["hb_test_good"]
    assert any(name in r.getMessage() for r in caplog.records if r.levelno == logging.ERROR)


def test_a_folder_without_plugin_py_is_not_a_plugin(tmp_path):
    registry = plugins.load_plugins(plugins_dir=_plugins_dir(tmp_path, "hb_test_not_a_plugin"))
    assert registry.loaded == [] and registry.failed == []


def test_a_missing_folder_is_logged_not_raised(tmp_path, caplog):
    with caplog.at_level(logging.ERROR, logger=plugins.logger.name):
        registry = plugins.load_plugins(plugins_dir=tmp_path / "nowhere")
    assert registry.loaded == []
    assert [p.name for p in registry.failed] == [str(tmp_path / "nowhere")]
    assert any("nowhere" in r.getMessage() for r in caplog.records)


class _EntryPoint:
    def __init__(self, name, target):
        self.name = name
        self.value = f"{name}:register"
        self._target = target

    def load(self):
        if isinstance(self._target, Exception):
            raise self._target
        return self._target


class _EpScraper(CatalogueScraper):
    scraper_type = "ep_shop"
    display_name = "Entry Point Shop"
    default_base_url = "https://ep.example.com"


def test_entry_points_load_and_a_failing_one_is_skipped(monkeypatch):
    def register(registry):
        registry.add_scraper(_EpScraper, hosts=["ep.example.com"], label="EP Shop")

    monkeypatch.setattr(plugins, "_entry_points", lambda: [
        _EntryPoint("ep_ok", register),
        _EntryPoint("ep_bad", ImportError("no such module")),
    ])
    registry = plugins.load_plugins(plugins_dir=None)
    assert [(p.name, p.origin) for p in registry.loaded] == [("ep_ok", "entry point ep_ok:register")]
    assert [p.name for p in registry.failed] == ["ep_bad"]
    assert registry.scraper_type("ep_shop").label == "EP Shop"
    assert registry.scraper_type("ep_shop").source == "ep_ok"


def test_an_entry_point_may_name_a_module_with_register(monkeypatch, tmp_path):
    sys.path.insert(0, str(_plugins_dir(tmp_path, "hb_test_good")))
    import hb_test_good.plugin as module

    monkeypatch.setattr(plugins, "_entry_points", lambda: [_EntryPoint("good", module)])
    registry = plugins.load_plugins(plugins_dir=None)
    assert registry.scraper_type("fake_shop").source == "good"


def test_a_plugin_may_replace_a_built_in_scraper(monkeypatch, caplog):
    built_in = plugins.load_plugins(plugins_dir=None).scraper_types()[0]

    class Replacement(CatalogueScraper):
        scraper_type = built_in.name
        display_name = "Replacement"

    monkeypatch.setattr(plugins, "_entry_points", lambda: [
        _EntryPoint("replacer", lambda r: r.add_scraper(Replacement)),
    ])
    with caplog.at_level(logging.WARNING, logger=plugins.logger.name):
        registry = plugins.load_plugins(plugins_dir=None)
    assert registry.scraper_type(built_in.name).source == "replacer"
    assert registry.scraper_class(built_in.name) is Replacement
    assert any("replaces" in r.getMessage() for r in caplog.records)


def test_two_plugins_may_not_claim_the_same_scraper(monkeypatch):
    monkeypatch.setattr(plugins, "_entry_points", lambda: [
        _EntryPoint("first", lambda r: r.add_scraper(_EpScraper)),
        _EntryPoint("second", lambda r: r.add_scraper(_EpScraper, label="Again")),
    ])
    registry = plugins.load_plugins(plugins_dir=None)
    assert [p.name for p in registry.loaded] == ["first"]
    assert [p.name for p in registry.failed] == ["second"]
    assert registry.scraper_type("ep_shop").source == "first"


def test_the_same_plugin_name_twice_loads_once(monkeypatch, tmp_path):
    sys.path.insert(0, str(_plugins_dir(tmp_path / "ep", "hb_test_good")))
    import hb_test_good.plugin as module

    monkeypatch.setattr(plugins, "_entry_points", lambda: [_EntryPoint("hb_test_good", module)])
    registry = plugins.load_plugins(plugins_dir=_plugins_dir(tmp_path / "dir", "hb_test_good"))
    assert [p.name for p in registry.loaded] == ["hb_test_good"]
    assert registry.failed == []


def test_registration_refuses_what_it_cannot_use():
    registry = plugins.PluginRegistry()
    with pytest.raises(ValueError):
        registry.add_scraper(CatalogueScraper)  # no scraper_type

    class NotACatalogueScraper:
        scraper_type = "old_page_scraper"

    with pytest.raises(ValueError):
        registry.add_scraper(NotACatalogueScraper)
    with pytest.raises(ValueError):
        registry.add_router(object(), access="public")
    with pytest.raises(ValueError):
        registry.add_seed("", lambda s: None)


def test_get_registry_loads_once(monkeypatch):
    calls = []
    real = plugins.load_plugins

    def counting(**kwargs):
        calls.append(kwargs)
        return real(plugins_dir=None)

    monkeypatch.setattr(plugins, "load_plugins", counting)
    monkeypatch.setattr(plugins, "_REGISTRY", None)
    first = plugins.get_registry()
    assert plugins.get_registry() is first
    assert len(calls) == 1
