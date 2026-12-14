"""Sign-in brute-force protection (#574).

The throttle is off under TESTING (like slowapi's limiter), so the rest of the
suite can fail a login as often as it likes; the ``throttle_on`` fixture turns
it on for one test with an empty store and turns it off again afterwards.
"""

import pytest
from fastapi.testclient import TestClient

from auth import get_password_hash
from Database.Models.users import Users, UserRole
from main import app
from modules.login_throttle import LoginThrottle, login_throttle
from utils import client_ip as client_ip_module

API_BASE_URL = "http://testserver/api"

PASSWORD = "pw-throttle-123"


@pytest.fixture
def throttle_on():
    login_throttle.reset()
    login_throttle.enabled = True
    try:
        yield login_throttle
    finally:
        login_throttle.enabled = False
        login_throttle.reset()


def _user(db_session, username, role=UserRole.brewer):
    user = Users(
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(PASSWORD),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _login(client, username, password):
    return client.post("/auth/token", data={"username": username, "password": password})


def _client_from(ip):
    """A test client whose TCP peer is ``ip``. Use it alongside the ``client``
    fixture, which is what points the app at the test database."""
    return TestClient(app, base_url=API_BASE_URL, client=(ip, 50000))


# ---------------------------------------------------------------------------
# The store, with a fake clock
# ---------------------------------------------------------------------------
class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _throttle(clock, per_ip=10, per_account=5, window=900):
    return LoginThrottle(
        max_per_ip=per_ip, max_per_account=per_account, window_seconds=window, clock=clock
    )


def test_account_is_closed_after_five_failures_and_reopens_after_the_window():
    clock = _Clock()
    t = _throttle(clock)
    for _ in range(4):
        t.record_failure("198.51.100.1", "brewer")
        assert t.retry_after("198.51.100.1", "brewer") == 0
    t.record_failure("198.51.100.1", "brewer")
    assert t.retry_after("198.51.100.1", "brewer") == 900
    # From another address too: the account is what is closed.
    assert t.retry_after("203.0.113.9", "brewer") == 900

    clock.now += 600
    assert t.retry_after("203.0.113.9", "brewer") == 300
    clock.now += 300
    assert t.retry_after("203.0.113.9", "brewer") == 0


def test_the_window_slides():
    """Failures spread out further than the window never add up to a lockout."""
    clock = _Clock()
    t = _throttle(clock)
    for _ in range(20):
        t.record_failure("198.51.100.1", "brewer")
        clock.now += 200  # 4.5 failures per 900 s
        assert t.retry_after("198.51.100.1", "brewer") == 0


def test_an_ip_is_closed_after_ten_failures_across_accounts():
    clock = _Clock()
    t = _throttle(clock)
    for i in range(10):
        t.record_failure("198.51.100.1", f"user{i}")
    assert t.retry_after("198.51.100.1", "someone-else") == 900
    # Another address may still try those accounts (each failed once).
    assert t.retry_after("203.0.113.9", "user0") == 0


def test_success_clears_both_counters():
    clock = _Clock()
    t = _throttle(clock)
    for _ in range(4):
        t.record_failure("198.51.100.1", "brewer")
    t.record_success("198.51.100.1", "brewer")
    for _ in range(4):
        t.record_failure("198.51.100.1", "brewer")
    assert t.retry_after("198.51.100.1", "brewer") == 0


def test_account_names_are_case_folded():
    clock = _Clock()
    t = _throttle(clock)
    for name in ("Admin", "ADMIN", " admin", "admin ", "aDmIn"):
        t.record_failure("198.51.100.1", name)
    assert t.retry_after("203.0.113.9", "admin") > 0


def test_disabled_throttle_never_refuses():
    clock = _Clock()
    t = _throttle(clock)
    t.enabled = False
    for _ in range(50):
        t.record_failure("198.51.100.1", "brewer")
    assert t.retry_after("198.51.100.1", "brewer") == 0


def test_the_store_is_bounded(monkeypatch):
    import modules.login_throttle as module

    monkeypatch.setattr(module, "MAX_KEYS", 50)
    clock = _Clock()
    t = _throttle(clock)
    for i in range(500):
        t.record_failure(f"10.0.{i // 250}.{i % 250}", f"random-{i}")
    assert len(t._failures) <= 50


# ---------------------------------------------------------------------------
# POST /auth/token
# ---------------------------------------------------------------------------
def test_login_answers_429_after_five_failures_for_one_account(
    client, db_session, throttle_on
):
    _user(db_session, "victim")
    statuses = [_login(client, "victim", "guess").status_code for _ in range(5)]
    assert statuses == [401] * 5

    refused = _login(client, "victim", "guess")
    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) > 0
    assert "Too many failed sign-in attempts" in refused.json()["detail"]

    # The right password is refused too while the account is closed: the
    # answer must not tell a guesser that this one was correct.
    assert _login(client, "victim", PASSWORD).status_code == 429


def test_an_unknown_account_is_throttled_exactly_like_a_real_one(
    client, db_session, throttle_on, monkeypatch
):
    # One frozen instant for both runs: Retry-After counts whole seconds, and
    # with a live clock the second run could land a second later (899 != 900).
    frozen = login_throttle._clock()
    monkeypatch.setattr(login_throttle, "_clock", lambda: frozen)
    _user(db_session, "real")
    real = [_login(client, "real", "guess") for _ in range(6)]
    login_throttle.reset()
    ghost = [_login(client, "no-such-user", "guess") for _ in range(6)]

    assert [r.status_code for r in real] == [r.status_code for r in ghost]
    assert real[-1].json() == ghost[-1].json()
    assert real[-1].headers["Retry-After"] == ghost[-1].headers["Retry-After"]
    assert real[0].json() == ghost[0].json()


def test_a_successful_login_resets_the_count(client, db_session, throttle_on):
    _user(db_session, "typo")
    for _ in range(4):
        assert _login(client, "typo", "guess").status_code == 401
    assert _login(client, "typo", PASSWORD).status_code == 200
    for _ in range(4):
        assert _login(client, "typo", "guess").status_code == 401
    assert _login(client, "typo", PASSWORD).status_code == 200


def test_one_ip_is_stopped_after_ten_failures_across_accounts(
    client, db_session, throttle_on
):
    statuses = [_login(client, f"spray{i}", "guess").status_code for i in range(11)]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


def test_other_clients_are_not_affected_by_an_ip_lockout(client, db_session, throttle_on):
    _user(db_session, "owner")
    with _client_from("198.51.100.66") as attacker:
        for i in range(10):
            _login(attacker, f"spray{i}", "guess")
        assert _login(attacker, "owner", PASSWORD).status_code == 429
    with _client_from("198.51.100.7") as owner:
        assert _login(owner, "owner", PASSWORD).status_code == 200


def test_behind_a_trusted_proxy_the_cloudflare_address_is_the_client(
    client, db_session, throttle_on
):
    """Two browsers behind the same proxy get their own IP buckets."""
    saved = client_ip_module.trusted_networks()
    client_ip_module.set_trusted_networks("127.0.0.0/8,10.9.0.0/16")
    try:
        with _client_from("10.9.0.2") as proxy:
            for i in range(10):
                r = proxy.post(
                    "/auth/token",
                    data={"username": f"spray{i}", "password": "x"},
                    headers={"CF-Connecting-IP": "198.51.100.66"},
                )
                assert r.status_code == 401
            blocked = proxy.post(
                "/auth/token",
                data={"username": "another", "password": "x"},
                headers={"CF-Connecting-IP": "198.51.100.66"},
            )
            assert blocked.status_code == 429
            other = proxy.post(
                "/auth/token",
                data={"username": "another", "password": "x"},
                headers={"CF-Connecting-IP": "198.51.100.7"},
            )
            assert other.status_code == 401
    finally:
        client_ip_module.set_trusted_networks([str(n) for n in saved])


def test_an_untrusted_peer_cannot_dodge_the_ip_limit_with_a_forged_header(
    client, db_session, throttle_on
):
    with _client_from("198.51.100.66") as attacker:
        statuses = [
            attacker.post(
                "/auth/token",
                data={"username": f"spray{i}", "password": "x"},
                headers={"CF-Connecting-IP": f"203.0.113.{i}", "X-Forwarded-For": f"192.0.2.{i}"},
            ).status_code
            for i in range(11)
        ]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


def test_the_throttle_is_off_under_the_test_suite_by_default(client):
    """Other tests fail logins freely: no 429 without the fixture."""
    assert login_throttle.enabled is False
    statuses = [_login(client, "nobody", "wrong").status_code for _ in range(12)]
    assert statuses == [401] * 12


# ---------------------------------------------------------------------------
# PUT /users/{id}: the current-password check
# ---------------------------------------------------------------------------
def test_wrong_current_password_is_throttled_too(client, db_session, throttle_on):
    user = _user(db_session, "pwchanger")
    token = _login(client, "pwchanger", PASSWORD).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    def change(current):
        return client.put(
            f"/users/{user.id}",
            json={"password": "a-brand-new-password", "current_password": current},
            headers=headers,
        )

    assert [change("guess").status_code for _ in range(5)] == [403] * 5
    refused = change(PASSWORD)
    assert refused.status_code == 429
    assert "Retry-After" in refused.headers
    # ...and it is the same account counter as the login form's.
    assert _login(client, "pwchanger", PASSWORD).status_code == 429
