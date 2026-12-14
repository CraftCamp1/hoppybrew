"""Backend plugins: how an install adds its own scrapers, seeds, API routes
and background tasks without changing the public code.

Where plugins come from:

- every installed distribution exposing the entry-point group
  ``hoppybrew.plugins`` (``pip install`` a plugin package into the image);
- every package with a ``plugin.py`` inside the folder that
  ``HOPPYBREW_PLUGINS_DIR`` names (mount a folder into the container). Unset,
  which is the default, means no folder is read. The folder goes on
  ``sys.path`` and ``<package>.plugin`` is imported, so a plugin can import its
  own modules as ``<package>.something``.

Each plugin exposes ``register(registry)``: an entry point names the function
or a module that has one. It receives a ``PluginRegistry`` of its own and
calls ``add_scraper``, ``add_seed``, ``add_router`` and
``add_background_task`` on it. Only if ``register`` returns normally is what
it added merged into the app's registry, so a plugin that fails half-way
leaves nothing behind. A plugin that cannot be imported, has no ``register``,
raises, or claims a scraper type another plugin already has is logged at
ERROR and skipped: a plugin never stops the app from starting.

A plugin may replace a built-in scraper type (a warning says so). There are
no plugin migrations: plugins use the tables that exist.

``get_registry()`` loads once per process and is what the app reads; the
lifespan in ``main.py`` calls it at startup, so the log shows what loaded
before the first request. No FastAPI here: ``api/plugin_mount.py`` mounts the
routers and runs the background tasks.
"""

from __future__ import annotations

import importlib
import os
import sys
import threading
import traceback
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union
from urllib.parse import urlparse

from logger_config import get_logger

logger = get_logger(__name__)

ENTRY_POINT_GROUP = "hoppybrew.plugins"
PLUGINS_DIR_ENV = "HOPPYBREW_PLUGINS_DIR"
BUILT_IN = "built-in"

# Who may call a plugin's routes: the router guards of api/router.py.
ACCESS_LEVELS = ("read", "read_write", "write", "admin")


@dataclass(frozen=True)
class ScraperType:
    """One value of ``scraper_configurations.scraper_type``."""

    name: str
    cls: type
    label: str
    # "catalogue": a whole-catalogue scraper (Services/Scrapers/catalogue_base),
    # the one kind there is.
    kind: str
    # What a new configuration of this type starts from: base_url and
    # rate_limit_seconds.
    default_config: Dict[str, Any]
    # Website hosts (without "www.") whose suppliers get this type.
    hosts: Tuple[str, ...]
    source: str = BUILT_IN


@dataclass(frozen=True)
class Seed:
    name: str
    # Called with a database session; returns whatever it wants to report.
    fn: Callable[[Any], Any]
    description: str
    source: str = BUILT_IN


@dataclass(frozen=True)
class PluginRouter:
    router: Any
    prefix: str
    access: str
    source: str


@dataclass(frozen=True)
class BackgroundTask:
    name: str
    # Called once at startup (it may be a coroutine function); what it returns
    # is handed to ``stop`` at shutdown.
    start: Callable[[], Any]
    stop: Optional[Callable[[Any], Any]]
    source: str


@dataclass(frozen=True)
class PluginRecord:
    """A plugin that loaded, or one that did not (``error`` says why)."""

    name: str
    origin: str
    error: Optional[str] = None


def _host(url: Optional[str]) -> str:
    if not url:
        return ""
    host = urlparse(url if "//" in url else f"https://{url}").netloc.lower()
    host = host.split(":")[0]
    return host[4:] if host.startswith("www.") else host


class PluginRegistry:
    """What the built-ins and the plugins registered."""

    def __init__(self, source: str = BUILT_IN):
        self.source = source
        self._scrapers: Dict[str, ScraperType] = {}
        self._seeds: Dict[str, Seed] = {}
        self.routers: List[PluginRouter] = []
        self.background_tasks: List[BackgroundTask] = []
        self.loaded: List[PluginRecord] = []
        self.failed: List[PluginRecord] = []

    # -- what a plugin calls ---------------------------------------------

    def add_scraper(
        self,
        cls: type,
        *,
        name: Optional[str] = None,
        label: Optional[str] = None,
        hosts: Iterable[str] = (),
        default_config: Optional[Dict[str, Any]] = None,
        kind: Optional[str] = None,
    ) -> None:
        """Register a scraper class as a ``scraper_type``.

        The class is a whole-catalogue scraper: a subclass of
        ``Services.Scrapers.catalogue_base.CatalogueScraper``, which is what
        the orchestrator runs. ``name``, ``label`` and the default
        configuration are read from the class (``scraper_type``,
        ``display_name``, ``default_base_url``, ``default_delay_seconds``)
        when not given.
        """
        from Services.Scrapers.catalogue_base import CatalogueScraper

        type_name = (name or getattr(cls, "scraper_type", "") or "").strip().lower()
        if not type_name:
            raise ValueError(f"{cls!r} has no scraper_type; pass name=")
        if not (isinstance(cls, type) and issubclass(cls, CatalogueScraper)):
            raise ValueError(f"{cls!r} is not a CatalogueScraper subclass")
        if kind is None:
            kind = "catalogue"
        defaults = {
            "base_url": getattr(cls, "default_base_url", "") or "",
            "rate_limit_seconds": int(getattr(cls, "default_delay_seconds", 2) or 2),
        }
        defaults.update(default_config or {})
        self._scrapers[type_name] = ScraperType(
            name=type_name,
            cls=cls,
            label=label or getattr(cls, "display_name", "") or type_name,
            kind=kind,
            default_config=defaults,
            hosts=tuple(_host(h) for h in hosts if _host(h)),
            source=self.source,
        )

    def add_seed(self, name: str, fn: Callable[[Any], Any], *, description: str = "") -> None:
        """Register a seed that ``python -m seeds <name>`` runs."""
        if not name or not callable(fn):
            raise ValueError("a seed needs a name and a function")
        self._seeds[name] = Seed(name=name, fn=fn, description=description, source=self.source)

    def add_router(self, router: Any, *, prefix: str = "", access: str = "write") -> None:
        """Register an APIRouter. It is served under
        ``/api/plugins/<plugin name><prefix>``, behind the guard ``access``
        names (one of ``ACCESS_LEVELS``; there is no public option)."""
        if access not in ACCESS_LEVELS:
            raise ValueError(f"access must be one of {ACCESS_LEVELS}, not {access!r}")
        if prefix and not prefix.startswith("/"):
            prefix = "/" + prefix
        self.routers.append(PluginRouter(router=router, prefix=prefix.rstrip("/"), access=access, source=self.source))

    def add_background_task(
        self,
        start: Callable[[], Any],
        stop: Optional[Callable[[Any], Any]] = None,
        *,
        name: Optional[str] = None,
    ) -> None:
        """Register something to start at startup and stop at shutdown, like
        ``modules/device_quiet.start_watch`` / ``stop_watch``."""
        if not callable(start):
            raise ValueError("start must be callable")
        self.background_tasks.append(BackgroundTask(
            name=name or getattr(start, "__name__", "task"), start=start, stop=stop, source=self.source,
        ))

    # -- what the app reads ------------------------------------------------

    def scraper_types(self) -> List[ScraperType]:
        return sorted(self._scrapers.values(), key=lambda t: (t.label.lower(), t.name))

    def scraper_type(self, name: Optional[str]) -> Optional[ScraperType]:
        return self._scrapers.get((name or "").strip().lower())

    def scraper_class(self, name: Optional[str]) -> Optional[type]:
        found = self.scraper_type(name)
        return found.cls if found else None

    def scraper_for_url(self, url: Optional[str]) -> Optional[ScraperType]:
        """The scraper type whose hosts include this website's host."""
        host = _host(url)
        if not host:
            return None
        for scraper in self._scrapers.values():
            for known in scraper.hosts:
                if host == known or host.endswith("." + known):
                    return scraper
        return None

    def seeds(self) -> List[Seed]:
        return sorted(self._seeds.values(), key=lambda s: s.name)

    def seed(self, name: str) -> Optional[Seed]:
        return self._seeds.get(name)

    # -- merging one plugin in ------------------------------------------------

    def _merge(self, plugin: "PluginRegistry") -> None:
        """Add what ``plugin`` registered; refuse (ValueError, nothing merged)
        a scraper type or seed another plugin already has."""
        for name, scraper in plugin._scrapers.items():
            existing = self._scrapers.get(name)
            if existing is not None and existing.source != BUILT_IN:
                raise ValueError(f"scraper type {name!r} is already registered by plugin {existing.source!r}")
        for name, seed in plugin._seeds.items():
            existing_seed = self._seeds.get(name)
            if existing_seed is not None and existing_seed.source != BUILT_IN:
                raise ValueError(f"seed {name!r} is already registered by plugin {existing_seed.source!r}")
        for name, scraper in plugin._scrapers.items():
            if name in self._scrapers:
                logger.warning(
                    "Plugin %s replaces the built-in scraper type %r", plugin.source, name
                )
            self._scrapers[name] = scraper
        for name, seed in plugin._seeds.items():
            if name in self._seeds:
                logger.warning("Plugin %s replaces the built-in seed %r", plugin.source, name)
            self._seeds[name] = seed
        self.routers.extend(plugin.routers)
        self.background_tasks.extend(plugin.background_tasks)


# ----------------------------------------------------------------------
# Built-ins
# ----------------------------------------------------------------------

def register_builtins(registry: PluginRegistry) -> None:
    """The scraper types and seeds the public app ships with."""
    # One generic type: any shop whose sitemap lists product pages that carry
    # schema.org product data. A particular shop's scraper (with its hosts) is
    # a plugin's business; see examples/plugins/example_shop.
    from Services.Scrapers.generic_sitemap_scraper import GenericSitemapShopScraper

    registry.add_scraper(GenericSitemapShopScraper)

    from seeds import builtin_seeds

    for name, (fn, description) in builtin_seeds().items():
        registry.add_seed(name, fn, description=description)


# ----------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------

def _entry_points() -> List[Any]:
    return list(metadata.entry_points(group=ENTRY_POINT_GROUP))


def _register_function(target: Union[ModuleType, Callable[..., Any], Any]) -> Callable[[PluginRegistry], Any]:
    if isinstance(target, ModuleType):
        target = getattr(target, "register", None)
    if not callable(target):
        raise TypeError("the plugin has no register(registry) function")
    return target


def _error_text(error: BaseException) -> str:
    return "".join(traceback.format_exception_only(type(error), error)).strip()


def _load_one(
    registry: PluginRegistry,
    name: str,
    origin: str,
    load: Callable[[], Any],
) -> None:
    if any(p.name == name for p in registry.loaded):
        logger.warning("Plugin %s (%s) is already loaded; this copy is skipped", name, origin)
        return
    staging = PluginRegistry(source=name)
    try:
        register = _register_function(load())
        register(staging)
        registry._merge(staging)
    except (Exception, SystemExit) as error:  # a plugin must never stop the app
        registry.failed.append(PluginRecord(name=name, origin=origin, error=_error_text(error)))
        logger.error("Plugin %s (%s) was skipped: %s", name, origin, _error_text(error), exc_info=True)
        return
    registry.loaded.append(PluginRecord(name=name, origin=origin))
    logger.info(
        "Plugin %s loaded from %s: %d scraper type(s), %d seed(s), %d router(s), %d background task(s)",
        name, origin, len(staging._scrapers), len(staging._seeds),
        len(staging.routers), len(staging.background_tasks),
    )


def _folder_plugins(folder: Path) -> List[Path]:
    return sorted(p for p in folder.iterdir() if p.is_dir() and (p / "plugin.py").is_file())


_DEFAULT = object()


def load_plugins(*, plugins_dir: Any = _DEFAULT) -> PluginRegistry:
    """A new registry: the built-ins, then every entry point, then every
    package in the plugins folder (``plugins_dir``, else the env var)."""
    registry = PluginRegistry()
    register_builtins(registry)

    for entry_point in _entry_points():
        _load_one(registry, entry_point.name, f"entry point {entry_point.value}", entry_point.load)

    folder_setting = os.getenv(PLUGINS_DIR_ENV) if plugins_dir is _DEFAULT else plugins_dir
    if folder_setting:
        folder = Path(folder_setting)
        if not folder.is_dir():
            message = f"{PLUGINS_DIR_ENV} is {folder}, which is not a folder; no plugins were read from it"
            registry.failed.append(PluginRecord(name=str(folder), origin=PLUGINS_DIR_ENV, error=message))
            logger.error(message)
        else:
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            for package in _folder_plugins(folder):
                _load_one(
                    registry, package.name, str(package),
                    lambda package=package: importlib.import_module(f"{package.name}.plugin"),
                )
    return registry


_REGISTRY: Optional[PluginRegistry] = None
_LOCK = threading.Lock()


def get_registry() -> PluginRegistry:
    """The process's registry, loaded on first use."""
    global _REGISTRY
    with _LOCK:
        if _REGISTRY is None:
            _REGISTRY = load_plugins()
        return _REGISTRY


def set_registry(registry: Optional[PluginRegistry]) -> None:
    """Replace the process's registry (tests; None loads afresh next time)."""
    global _REGISTRY
    with _LOCK:
        _REGISTRY = registry


__all__ = [
    "ACCESS_LEVELS",
    "BUILT_IN",
    "BackgroundTask",
    "ENTRY_POINT_GROUP",
    "PLUGINS_DIR_ENV",
    "PluginRecord",
    "PluginRegistry",
    "PluginRouter",
    "ScraperType",
    "Seed",
    "get_registry",
    "load_plugins",
    "set_registry",
]
