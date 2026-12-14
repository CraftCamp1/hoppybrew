"""Serving what plugins registered (modules/plugins.py): their API routers,
mounted under ``/api/plugins/<plugin name>``, and their background tasks,
started at startup and stopped at shutdown.

A router or task that fails is logged and left out; it never stops the app.
Called from the lifespan in ``main.py``.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
from typing import Any, List, Tuple

from fastapi import Depends, FastAPI

from auth import (
    require_active_user,
    require_admin_if_auth_enabled,
    require_writer,
    require_writer_unless_read,
)
from logger_config import get_logger
from modules.plugins import BackgroundTask, PluginRegistry

logger = get_logger(__name__)

# The router guards of api/router.py, by the name a plugin gives them.
GUARDS = {
    "read": [Depends(require_active_user)],
    "read_write": [Depends(require_writer_unless_read)],
    "write": [Depends(require_writer)],
    "admin": [Depends(require_admin_if_auth_enabled)],
}

PLUGIN_PATH = "/plugins"


def mount_plugin_routers(app: FastAPI, registry: PluginRegistry, api_prefix: str = "/api") -> List[str]:
    """Include each plugin router once; returns the prefixes mounted now."""
    mounted = getattr(app.state, "plugin_routers_mounted", None)
    if mounted is None:
        mounted = set()
        app.state.plugin_routers_mounted = mounted
    prefixes = []
    for entry in registry.routers:
        if id(entry.router) in mounted:
            continue
        prefix = f"{api_prefix}{PLUGIN_PATH}/{entry.source}{entry.prefix}"
        try:
            app.include_router(
                entry.router,
                prefix=prefix,
                dependencies=GUARDS[entry.access],
                tags=[f"plugin: {entry.source}"],
            )
        except Exception:
            logger.error("Plugin %s: its router at %s was not mounted", entry.source, prefix, exc_info=True)
            continue
        mounted.add(id(entry.router))
        prefixes.append(prefix)
        logger.info("Plugin %s: router mounted at %s (%s)", entry.source, prefix, entry.access)
    return prefixes


async def start_plugin_tasks(registry: PluginRegistry) -> List[Tuple[BackgroundTask, Any]]:
    """Start each background task. ``start`` should return quickly (create an
    asyncio task and return it); a coroutine function is awaited."""
    started = []
    for task in registry.background_tasks:
        try:
            handle = task.start()
            if inspect.isawaitable(handle) and not isinstance(handle, asyncio.Task):
                handle = await handle
        except Exception:
            logger.error("Plugin %s: background task %s did not start", task.source, task.name, exc_info=True)
            continue
        started.append((task, handle))
    return started


async def stop_plugin_tasks(started: List[Tuple[BackgroundTask, Any]]) -> None:
    """Stop what ``start_plugin_tasks`` started, last first. With no ``stop``,
    an asyncio task is cancelled."""
    for task, handle in reversed(started):
        try:
            if task.stop is not None:
                result = task.stop(handle)
                if inspect.isawaitable(result):
                    await result
            elif isinstance(handle, asyncio.Task):
                handle.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await handle
        except Exception:
            logger.error("Plugin %s: background task %s did not stop cleanly", task.source, task.name, exc_info=True)
