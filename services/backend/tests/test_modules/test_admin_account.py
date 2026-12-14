"""Tests for the admin account startup step (modules/admin_account.py).

Two layers: ``seed_or_reset_admin`` (seed + env-driven recovery, unchanged by
#219 T3 apart from its new home) and ``ensure_admin_account``, which decides
what startup *says* about the database it found.
"""

import logging

from modules.admin_account import (
    ADMIN_MISSING,
    ADMIN_NOT_REQUIRED,
    ADMIN_PRESENT,
    ADMIN_RESET,
    ADMIN_SEEDED,
    ensure_admin_account,
    has_active_admin,
    seed_or_reset_admin,
)
from types import SimpleNamespace

from auth import get_password_hash, verify_password
from Database.Models.users import Users, UserRole


def _settings(password="seedpass", reset=False, username="admin"):
    return SimpleNamespace(
        ADMIN_USERNAME=username,
        ADMIN_EMAIL=f"{username}@example.com",
        ADMIN_PASSWORD=password,
        ADMIN_RESET=reset,
    )


def _add_admin(db, username="admin", password="original", active=True, role=None):
    db.add(
        Users(
            username=username,
            email=f"{username}@example.com",
            hashed_password=get_password_hash(password),
            role=role or UserRole.admin,
            is_active=active,
        )
    )
    db.commit()


# ---------------------------------------------------------------------------
# seed + recovery
# ---------------------------------------------------------------------------


def test_seeds_admin_when_none_exists(db_session):
    assert seed_or_reset_admin(db_session, _settings(password="seedpass")) == "seeded"
    user = db_session.query(Users).filter(Users.username == "admin").first()
    assert user is not None
    assert user.role == UserRole.admin and user.is_active
    assert verify_password("seedpass", user.hashed_password)


def test_noop_when_no_password(db_session):
    assert seed_or_reset_admin(db_session, _settings(password="")) == "noop"
    assert db_session.query(Users).filter(Users.username == "admin").first() is None


def test_does_not_change_existing_admin_without_reset(db_session):
    _add_admin(db_session)

    assert seed_or_reset_admin(db_session, _settings(password="different")) == "noop"
    user = db_session.query(Users).filter(Users.username == "admin").first()
    assert verify_password("original", user.hashed_password)
    assert not verify_password("different", user.hashed_password)


def test_reset_forces_password_from_env(db_session):
    _add_admin(db_session, active=False, role=UserRole.viewer)

    result = seed_or_reset_admin(
        db_session, _settings(password="recovered", reset=True)
    )
    assert result == "reset"
    user = db_session.query(Users).filter(Users.username == "admin").first()
    assert verify_password("recovered", user.hashed_password)
    # Reset also restores admin role + active flag.
    assert user.role == UserRole.admin and user.is_active


# ---------------------------------------------------------------------------
# has_active_admin
# ---------------------------------------------------------------------------


def test_has_active_admin_ignores_disabled_and_non_admin_users(db_session):
    assert has_active_admin(db_session) is False

    _add_admin(db_session, username="retired", active=False)
    _add_admin(db_session, username="brewer", role=UserRole.viewer)
    assert has_active_admin(db_session) is False, (
        "a disabled admin and an active viewer are both unable to administer"
    )

    _add_admin(db_session, username="alice")
    assert has_active_admin(db_session) is True


# ---------------------------------------------------------------------------
# ensure_admin_account: the three cases the task asks for, plus the trap
# ---------------------------------------------------------------------------


def test_no_admin_and_no_password_with_auth_on_is_reported(db_session, caplog):
    """The one state that matters: nobody can log in, and nothing can fix it.

    Reported at ERROR and (via app.state) through /health, not by refusing to
    start - see the module docstring for why this differs from the schema step.

    Since release phase 3 this needs users in the table (here: only a disabled
    admin): an EMPTY table gets a generated admin instead (tests below).
    """
    _add_admin(db_session, username="retired", active=False)
    logger = logging.getLogger("test_admin_account")
    with caplog.at_level(logging.ERROR, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session, _settings(password=""), auth_enforced=True, logger=logger
        )

    assert state == ADMIN_MISSING
    assert "HOPPYBREW_ADMIN_PASSWORD is unset" in caplog.text
    # Reported, not papered over: no user was invented.
    assert db_session.query(Users).count() == 1


def test_an_existing_admin_with_no_password_starts_quietly(db_session, caplog):
    """This is exactly how live runs, and it must stay silent.

    Live's admin has been in the database since 2026-07 with
    ``HOPPYBREW_ADMIN_PASSWORD`` deliberately unset, so the old lifespan's
    "AUTH_ENABLED but HOPPYBREW_ADMIN_PASSWORD is unset" warning fired on every
    single start. A warning that is always wrong is how a real one gets missed.
    """
    _add_admin(db_session, username="alice")
    logger = logging.getLogger("test_admin_account")

    with caplog.at_level(logging.WARNING, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session, _settings(password=""), auth_enforced=True, logger=logger
        )

    assert state == ADMIN_PRESENT
    said = [r.getMessage() for r in caplog.records if r.name == "test_admin_account"]
    assert said == [], f"startup should say nothing here, said: {said}"


def test_a_password_seeds_the_admin(db_session):
    state = ensure_admin_account(
        db_session, _settings(password="seedpass"), auth_enforced=True
    )
    assert state == ADMIN_SEEDED
    assert has_active_admin(db_session) is True


def test_a_password_plus_reset_recovers_the_admin(db_session):
    _add_admin(db_session, active=False, role=UserRole.viewer)
    state = ensure_admin_account(
        db_session,
        _settings(password="recovered", reset=True),
        auth_enforced=True,
    )
    assert state == ADMIN_RESET
    assert has_active_admin(db_session) is True


def test_a_disabled_admin_and_a_password_without_reset_is_still_missing(db_session):
    """The trap behind reading the state off the database instead of the branch.

    A password is set, so the seed runs - and does nothing, because the
    username is taken and ``HOPPYBREW_ADMIN_RESET`` is not set. Reporting the
    seed's "noop" would call that healthy, but nobody can log in: the only
    admin is disabled. The remedy is in the logged message
    (``HOPPYBREW_ADMIN_RESET=true``), which is why it is worth distinguishing.
    """
    _add_admin(db_session, active=False)

    state = ensure_admin_account(
        db_session, _settings(password="irrelevant"), auth_enforced=True
    )

    assert state == ADMIN_MISSING


def test_no_admin_with_auth_off_is_not_a_problem(db_session):
    """Nothing is behind a token, so there is nothing to log in as."""
    state = ensure_admin_account(
        db_session, _settings(password=""), auth_enforced=False
    )
    assert state == ADMIN_NOT_REQUIRED


# ---------------------------------------------------------------------------
# First run without a configured password (release phase 3): no fixed
# default password anywhere. An empty users table gets a random one, shown
# once on the console; anything else behaves exactly as before.
# ---------------------------------------------------------------------------


def _console_records(caplog, name="test_admin_account"):
    return [r for r in caplog.records if r.name == name]


def test_first_run_without_password_generates_one_and_shows_it_once(
    db_session, caplog
):
    from modules.admin_account import ADMIN_GENERATED

    logger = logging.getLogger("test_admin_account")
    with caplog.at_level(logging.WARNING, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session, _settings(password=""), auth_enforced=True, logger=logger
        )

    assert state == ADMIN_GENERATED
    users = db_session.query(Users).all()
    assert len(users) == 1
    admin = users[0]
    assert admin.username == "admin"
    assert admin.role == UserRole.admin and admin.is_active

    records = _console_records(caplog)
    assert len(records) == 1, [r.getMessage() for r in records]
    banner = records[0]
    assert banner.levelno == logging.WARNING
    # The record carries the password, it works, and it is strong.
    password = banner.generated_password
    assert password in banner.getMessage()
    assert len(password) >= 20
    assert verify_password(password, admin.hashed_password)
    # Console only: the file handler (Activity Log) must never get it.
    assert getattr(banner, "console_only", False) is True

    # A second start: users exist now, so nothing is generated or shown again.
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="test_admin_account"):
        again = ensure_admin_account(
            db_session, _settings(password=""), auth_enforced=True, logger=logger
        )
    assert again == ADMIN_PRESENT
    assert _console_records(caplog) == []
    assert db_session.query(Users).count() == 1
    db_session.refresh(admin)
    assert verify_password(password, admin.hashed_password)


def test_two_first_runs_get_different_passwords(db_session, caplog):
    seen = []
    logger = logging.getLogger("test_admin_account")
    for _ in range(2):
        db_session.query(Users).delete()
        db_session.commit()
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="test_admin_account"):
            ensure_admin_account(
                db_session, _settings(password=""), auth_enforced=True,
                logger=logger,
            )
        seen.append(_console_records(caplog)[0].generated_password)
    assert seen[0] != seen[1]


def test_users_but_no_admin_and_no_password_is_still_reported_not_generated(
    db_session,
):
    """Only an EMPTY users table gets a generated admin.

    A database that has users but no active admin is somebody's real data;
    inventing an admin there would be a surprise. It stays ADMIN_MISSING with
    the recovery hint, exactly as before.
    """
    _add_admin(db_session, username="brewer", role=UserRole.viewer)

    state = ensure_admin_account(
        db_session, _settings(password=""), auth_enforced=True
    )

    assert state == ADMIN_MISSING
    assert db_session.query(Users).count() == 1


def test_no_admin_generated_when_auth_is_off(db_session):
    state = ensure_admin_account(
        db_session, _settings(password=""), auth_enforced=False
    )
    assert state == ADMIN_NOT_REQUIRED
    assert db_session.query(Users).count() == 0


def test_an_example_placeholder_password_is_never_used(db_session, caplog):
    """The example files' placeholder must not become a working password.

    ``HOPPYBREW_ADMIN_PASSWORD=change-me-please`` used to ship in
    ``.env.example``: copy the file, start, and the admin's password was public.
    A placeholder is now ignored on first run and a random one generated.
    """
    from modules.admin_account import ADMIN_GENERATED

    logger = logging.getLogger("test_admin_account")
    with caplog.at_level(logging.WARNING, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session,
            _settings(password="change-me-please"),
            auth_enforced=True,
            logger=logger,
        )

    assert state == ADMIN_GENERATED
    admin = db_session.query(Users).one()
    assert not verify_password("change-me-please", admin.hashed_password)
    assert "placeholder" in caplog.text


def test_a_placeholder_never_resets_an_existing_admin(db_session):
    _add_admin(db_session, password="original")

    state = ensure_admin_account(
        db_session,
        _settings(password="CHANGE_ME_TO_A_STRONG_PASSWORD", reset=True),
        auth_enforced=True,
    )

    assert state == ADMIN_PRESENT
    admin = db_session.query(Users).one()
    assert verify_password("original", admin.hashed_password)


def test_a_configured_password_still_seeds_without_any_banner(db_session, caplog):
    logger = logging.getLogger("test_admin_account")
    with caplog.at_level(logging.WARNING, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session, _settings(password="a-real-pass-1234"),
            auth_enforced=True, logger=logger,
        )
    assert state == ADMIN_SEEDED
    assert _console_records(caplog) == []


# ---------------------------------------------------------------------------
# a set password under the API's floor is never used (release phase 4, H3)
# ---------------------------------------------------------------------------


def test_a_too_short_password_is_never_seeded(db_session, caplog):
    """The API refuses a password under 8 characters; the env seed may not be
    a way around it. A new install gets a random admin instead."""
    from modules.admin_account import ADMIN_GENERATED

    logger = logging.getLogger("test_admin_account")
    with caplog.at_level(logging.WARNING, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session, _settings(password="admin12"), auth_enforced=True,
            logger=logger,
        )

    assert state == ADMIN_GENERATED
    admin = db_session.query(Users).one()
    assert not verify_password("admin12", admin.hashed_password)
    assert "shorter than 8 characters" in caplog.text
    assert "admin12" not in caplog.text


def test_a_too_short_password_never_resets_an_existing_admin(db_session, caplog):
    _add_admin(db_session, password="original")

    logger = logging.getLogger("test_admin_account")
    with caplog.at_level(logging.ERROR, logger="test_admin_account"):
        state = ensure_admin_account(
            db_session, _settings(password="short", reset=True),
            auth_enforced=True, logger=logger,
        )

    assert state == ADMIN_PRESENT
    admin = db_session.query(Users).one()
    assert verify_password("original", admin.hashed_password)
    assert "nothing was reset" in caplog.text
    assert "short" not in caplog.text.replace("shorter", "")


def test_a_password_of_exactly_the_floor_seeds(db_session):
    from Database.Schemas.auth import MIN_PASSWORD_LENGTH

    password = "x" * MIN_PASSWORD_LENGTH
    assert seed_or_reset_admin(db_session, _settings(password=password)) == ADMIN_SEEDED
    admin = db_session.query(Users).one()
    assert verify_password(password, admin.hashed_password)


def test_unusable_admin_password_reasons():
    from modules.admin_account import unusable_admin_password

    assert unusable_admin_password("") is None
    assert unusable_admin_password(None) is None
    assert unusable_admin_password("correct horse") is None
    assert "placeholder" in unusable_admin_password("change-me-please")
    assert "shorter than" in unusable_admin_password("1234567")
