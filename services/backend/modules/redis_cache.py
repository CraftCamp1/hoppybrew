"""Shared cache + Redis access with a safe in-process fallback (issue #140).

Redis is used only when ``REDIS_ENABLED`` is true *and* the server is reachable;
otherwise everything degrades to a small in-process TTL cache. This means the
app behaves exactly as before until Redis is actually provisioned — enabling it
is a pure opt-in that can't break a deployment that has no Redis.
"""

from __future__ import annotations

from logger_config import get_logger
import time
from typing import Optional

from config import settings

logger = get_logger(__name__)

_redis_client = None
_redis_checked = False


def get_redis():
    """Return a connected redis client, or None if disabled/unreachable.

    Cached after the first attempt so a missing Redis is only probed once.
    """
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True

    if not settings.REDIS_ENABLED:
        _redis_client = None
        return None
    try:
        import redis  # imported lazily so the dep is optional

        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
        )
        client.ping()
        _redis_client = client
        logger.info("Redis connected (%s)", settings.REDIS_URL)
    except Exception as exc:  # ImportError, ConnectionError, etc.
        logger.warning("Redis unavailable, using in-process fallback: %s", exc)
        _redis_client = None
    return _redis_client


def reset_redis_cache_state() -> None:
    """Test hook: forget the cached client/probe so env changes take effect."""
    global _redis_client, _redis_checked
    _redis_client = None
    _redis_checked = False


class TTLCache:
    """Tiny string cache: Redis when available, else an in-process dict.

    Only stores strings (callers serialize). Keeps the API trivial so it can
    back response caching, computed lookups, etc.
    """

    def __init__(self) -> None:
        self._mem: dict[str, tuple[float, str]] = {}

    def get(self, key: str) -> Optional[str]:
        client = get_redis()
        if client is not None:
            try:
                val = client.get(key)
                return val.decode() if isinstance(val, bytes) else val
            except Exception as exc:
                logger.warning("Redis GET failed (%s); falling back: %s", key, exc)
        # in-process
        entry = self._mem.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if expires_at and expires_at < time.time():
            self._mem.pop(key, None)
            return None
        return value

    def set(self, key: str, value: str, ttl_seconds: int = 300) -> None:
        client = get_redis()
        if client is not None:
            try:
                client.set(key, value, ex=ttl_seconds)
                return
            except Exception as exc:
                logger.warning("Redis SET failed (%s); falling back: %s", key, exc)
        self._mem[key] = (time.time() + ttl_seconds if ttl_seconds else 0.0, value)

    def delete(self, key: str) -> None:
        client = get_redis()
        if client is not None:
            try:
                client.delete(key)
            except Exception:
                pass
        self._mem.pop(key, None)


# Shared instance for app-wide use.
cache = TTLCache()
