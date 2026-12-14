"""Sign-in brute-force protection (#574).

Every failed password check is counted twice: against the client's IP address
and against the account name that was tried. Over a sliding window
(``LOGIN_FAILURE_WINDOW_SECONDS``, 15 minutes) an IP gets
``LOGIN_MAX_FAILURES_PER_IP`` failures (10) and an account
``LOGIN_MAX_FAILURES_PER_ACCOUNT`` (5); after that the endpoint answers 429
with ``Retry-After`` *before it checks the password*, until the oldest failure
in the window has aged out. So there is no permanent lockout: an account that
is being guessed at is closed for at most one window after the last failure,
and the owner can still sign in from anywhere once it reopens.

What it covers: ``POST /api/auth/token`` (the login form) and the
current-password check of ``PUT /api/users/{id}`` (changing your own password,
the app's only re-authentication). The "PIN" a user sees is Cloudflare Access's
one-time PIN, which Cloudflare checks and throttles; it never reaches the app.

Design points:

* **Nothing about the account leaks.** A name that does not exist is counted
  exactly like one that does, and the 429 is the same sentence either way.
* **A correct password clears the account's and the IP's counters,** so a
  brewer who fat-fingers a few times and then gets it right starts afresh.
* **One process, in memory.** The image runs a single uvicorn worker
  (Dockerfile CMD, no ``--workers``), so a dict behind a lock is the whole
  store; counters reset on restart, which only ever helps the user. With more
  workers each would count on its own, which multiplies the limits by the
  worker count; move the store to Redis before adding workers.
* **Bounded memory.** Each key keeps at most ``limit`` timestamps, expired keys
  are swept as new ones arrive, and past ``MAX_KEYS`` the oldest keys are
  dropped, so a flood of random usernames cannot grow the store without bound.
* **Client IP** comes from ``utils.client_ip``: proxy headers only from a
  trusted proxy.
"""

from __future__ import annotations

import math
import os
import threading
import time
from collections import OrderedDict, deque
from typing import Callable, Optional

from config import settings
from logger_config import get_logger

logger = get_logger(__name__)

#: Upper bound on tracked keys (IPs plus account names).
MAX_KEYS = 10_000
#: Account names longer than this are counted under their first 150 chars.
_MAX_ACCOUNT_KEY = 150

TOO_MANY_ATTEMPTS = (
    "Too many failed sign-in attempts. Wait {wait} and try again."
)


def _wait_words(seconds: int) -> str:
    if seconds <= 60:
        return "a minute"
    minutes = math.ceil(seconds / 60)
    return f"{minutes} minutes"


def too_many_attempts_detail(retry_after: int) -> str:
    return TOO_MANY_ATTEMPTS.format(wait=_wait_words(retry_after))


class LoginThrottle:
    def __init__(
        self,
        *,
        max_per_ip: int,
        max_per_account: int,
        window_seconds: int,
        enabled: bool = True,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_per_ip = max_per_ip
        self.max_per_account = max_per_account
        self.window = window_seconds
        self.enabled = enabled
        self._clock = clock
        self._lock = threading.Lock()
        # key -> deque of failure times, oldest first. OrderedDict so the
        # least recently touched key is the first to go when the store is full.
        self._failures: "OrderedDict[str, deque]" = OrderedDict()

    # -- keys ------------------------------------------------------------
    @staticmethod
    def _ip_key(ip: str) -> str:
        return "ip:" + (ip or "unknown")

    @staticmethod
    def _account_key(account: str) -> str:
        # Case-folded and trimmed, so "Admin " and "admin" share a counter.
        return "acct:" + (account or "").strip().casefold()[:_MAX_ACCOUNT_KEY]

    # -- internals (lock held) --------------------------------------------
    def _live(self, key: str, now: float) -> Optional[deque]:
        times = self._failures.get(key)
        if times is None:
            return None
        while times and times[0] <= now - self.window:
            times.popleft()
        if not times:
            del self._failures[key]
            return None
        return times

    def _wait(self, key: str, limit: int, now: float) -> int:
        times = self._live(key, now)
        if times is None or len(times) < limit:
            return 0
        # Blocked until the oldest of the last `limit` failures leaves.
        return max(1, math.ceil(times[-limit] + self.window - now))

    def _add(self, key: str, limit: int, now: float) -> None:
        times = self._live(key, now)
        if times is None:
            if len(self._failures) >= MAX_KEYS:
                self._sweep(now)
            while len(self._failures) >= MAX_KEYS:
                self._failures.popitem(last=False)
            times = self._failures[key] = deque(maxlen=max(1, limit))
        times.append(now)
        self._failures.move_to_end(key)

    def _sweep(self, now: float) -> None:
        for key in list(self._failures):
            self._live(key, now)

    # -- API ---------------------------------------------------------------
    def retry_after(self, ip: str, account: str) -> int:
        """Seconds until this IP may try this account again; 0 = go ahead."""
        if not self.enabled:
            return 0
        now = self._clock()
        with self._lock:
            return max(
                self._wait(self._ip_key(ip), self.max_per_ip, now),
                self._wait(self._account_key(account), self.max_per_account, now),
            )

    def record_failure(self, ip: str, account: str) -> None:
        if not self.enabled:
            return
        now = self._clock()
        with self._lock:
            self._add(self._ip_key(ip), self.max_per_ip, now)
            self._add(self._account_key(account), self.max_per_account, now)
            locked_ip = self._wait(self._ip_key(ip), self.max_per_ip, now)
            locked_acct = self._wait(
                self._account_key(account), self.max_per_account, now
            )
        if locked_ip or locked_acct:
            # No account name in the log: it may be a password typed into the
            # wrong box. The IP is what an operator needs to act on.
            logger.warning(
                "Sign-in throttled after repeated failures from %s (%s)",
                ip,
                "IP and account" if locked_ip and locked_acct
                else "IP" if locked_ip else "account",
            )

    def record_success(self, ip: str, account: str) -> None:
        if not self.enabled:
            return
        with self._lock:
            self._failures.pop(self._ip_key(ip), None)
            self._failures.pop(self._account_key(account), None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


login_throttle = LoginThrottle(
    max_per_ip=settings.LOGIN_MAX_FAILURES_PER_IP,
    max_per_account=settings.LOGIN_MAX_FAILURES_PER_ACCOUNT,
    window_seconds=settings.LOGIN_FAILURE_WINDOW_SECONDS,
    enabled=settings.LOGIN_THROTTLE_ENABLED and os.getenv("TESTING") != "1",
)
