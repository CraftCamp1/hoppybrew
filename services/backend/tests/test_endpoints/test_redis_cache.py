"""Shared cache + Redis opt-in fallback (issue #140).

These exercise the in-process fallback path (Redis disabled), which is the
default/prod-safe behaviour. The Redis path activates only when REDIS_ENABLED
is true and a server is reachable.
"""

import importlib

import modules.redis_cache as rc
import rate_limit
from config import settings


def test_get_redis_none_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_ENABLED", False)
    rc.reset_redis_cache_state()
    assert rc.get_redis() is None


def test_ttl_cache_memory_fallback(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_ENABLED", False)
    rc.reset_redis_cache_state()
    cache = rc.TTLCache()

    assert cache.get("missing") is None
    cache.set("k", "v", ttl_seconds=300)
    assert cache.get("k") == "v"
    cache.delete("k")
    assert cache.get("k") is None


def test_ttl_cache_expiry(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_ENABLED", False)
    rc.reset_redis_cache_state()
    cache = rc.TTLCache()

    cache.set("k", "v", ttl_seconds=10)
    # Jump the clock past the TTL.
    monkeypatch.setattr(rc.time, "time", lambda: 1e12)
    assert cache.get("k") is None


def test_rate_limit_storage_is_memory_without_redis(monkeypatch):
    # Default/prod-safe: no Redis -> in-memory limiter storage.
    monkeypatch.setattr(settings, "REDIS_ENABLED", False)
    assert rate_limit._rate_limit_storage_uri() == "memory://"


def test_redis_cache_module_imports_without_redis_package():
    # The redis package is imported lazily inside get_redis(); importing the
    # module must not require it.
    importlib.reload(rc)
    assert hasattr(rc, "cache")
