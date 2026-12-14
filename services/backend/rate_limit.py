"""
API rate limiting (slowapi).

Provides a single shared ``limiter`` used by:
- ``SlowAPIMiddleware`` in main.py for the global default limit, and
- ``@limiter.limit(...)`` decorators on sensitive endpoints (e.g. /auth/*).

The limiter is disabled under the test suite (TESTING=1) so the existing tests
don't trip limits; a dedicated test re-enables it to exercise the 429 path.
"""

import os

from fastapi import Request
from slowapi import Limiter

from config import settings
from utils.client_ip import client_ip


def client_key(request: Request) -> str:
    """Identify the caller by IP for rate limiting.

    ``utils.client_ip`` decides (#574): ``CF-Connecting-IP`` or the rightmost
    untrusted ``X-Forwarded-For`` hop when the TCP peer is a trusted proxy
    (``TRUSTED_PROXIES``), the socket peer otherwise. Until #574 the Cloudflare
    header was believed from anybody, so a LAN client talking to the app port
    directly could pick a fresh bucket per request by sending its own value.

    The raw leftmost ``X-Forwarded-For`` hop is never used: a proxy only
    *appends* to XFF, so a client can send a forged value that stays leftmost
    and rotate it per request to get a fresh rate-limit bucket each time (#321).
    """
    return client_ip(request)


def _rate_limit_storage_uri() -> str:
    """Durable, multi-worker rate-limit storage via Redis when enabled and
    reachable (#140); in-memory otherwise. Probing through get_redis() ensures
    slowapi is never pointed at an unreachable Redis (which would 500 requests).
    """
    if not settings.REDIS_ENABLED or os.getenv("TESTING") == "1":
        return "memory://"
    try:
        from modules.redis_cache import get_redis

        if get_redis() is not None:
            return settings.REDIS_URL
    except Exception:
        pass
    return "memory://"


limiter = Limiter(
    key_func=client_key,
    default_limits=[settings.RATE_LIMIT_DEFAULT],
    storage_uri=_rate_limit_storage_uri(),
    enabled=settings.RATE_LIMIT_ENABLED and os.getenv("TESTING") != "1",
    # headers_enabled is off: slowapi 0.1.9's X-RateLimit-* header injection
    # raises "parameter `response` must be an instance of
    # starlette.responses.Response" under starlette >= 0.50 (which prod resolves),
    # which 500s rate-limited responses (e.g. a successful /auth/token login).
    # Rate-limit enforcement (429s) is unaffected; only the info headers drop.
    headers_enabled=False,
)
