"""An existing install upgrades with no visible change (release phase 3).

Phase 3 removed every working default password: a first start with an empty
users table now gets a random admin password, shown once on the console. An
install that already has users must not notice any of it: no new required
environment variable, no password change, no new log line, no failed start.

These tests start the real lifespan the way an existing install does: auth
enforced, ``HOPPYBREW_ADMIN_PASSWORD`` unset, an admin already in the database.
"""

import asyncio
import logging

from fastapi import FastAPI

import main
from auth import get_password_hash, verify_password
from Database.Models.users import Users, UserRole
from modules.admin_account import ADMIN_PRESENT


def _existing_install(db, password="owner-chosen-pass"):
    db.add(
        Users(
            username="brewmaster",
            email="brewmaster@example.com",
            hashed_password=get_password_hash(password),
            role=UserRole.admin,
            is_active=True,
        )
    )
    db.add(
        Users(
            username="family",
            email="family@example.com",
            hashed_password=get_password_hash("family-pass"),
            role=UserRole.viewer,
            is_active=True,
        )
    )
    db.commit()


def _run_lifespan(app):
    async def _go():
        async with main.lifespan(app):
            pass

    asyncio.run(_go())


def test_startup_on_a_db_with_an_admin_changes_nothing(
    db_session, monkeypatch, caplog
):
    _existing_install(db_session)
    before = {
        u.username: (u.hashed_password, u.role, u.is_active)
        for u in db_session.query(Users).all()
    }

    # As the live .env has it: auth on, no admin password, no reset.
    monkeypatch.setattr(main, "_auth_is_enforced", lambda: True)
    monkeypatch.setattr(main.settings, "ADMIN_PASSWORD", "")
    monkeypatch.setattr(main.settings, "ADMIN_RESET", False)

    app = FastAPI()
    with caplog.at_level(logging.INFO):
        _run_lifespan(app)

    assert app.state.admin_account_state == ADMIN_PRESENT
    db_session.expire_all()
    after = {
        u.username: (u.hashed_password, u.role, u.is_active)
        for u in db_session.query(Users).all()
    }
    assert after == before, "an existing install's users must not change"
    owner = db_session.query(Users).filter(Users.username == "brewmaster").one()
    assert verify_password("owner-chosen-pass", owner.hashed_password)

    said = " ".join(r.getMessage() for r in caplog.records)
    assert "generated" not in said.lower()
    assert "placeholder" not in said.lower()
    assert not [r for r in caplog.records if getattr(r, "console_only", False)]


def test_startup_with_a_leftover_example_password_changes_nothing(
    db_session, monkeypatch
):
    """An old .env copied from the example still says change-me-please.

    The admin exists, so the value is ignored exactly as it was before.
    """
    _existing_install(db_session)
    monkeypatch.setattr(main, "_auth_is_enforced", lambda: True)
    monkeypatch.setattr(main.settings, "ADMIN_PASSWORD", "change-me-please")
    monkeypatch.setattr(main.settings, "ADMIN_RESET", False)

    app = FastAPI()
    _run_lifespan(app)

    assert app.state.admin_account_state == ADMIN_PRESENT
    owner = db_session.query(Users).filter(Users.username == "brewmaster").one()
    assert verify_password("owner-chosen-pass", owner.hashed_password)


def test_settings_need_no_new_environment_variable(monkeypatch, tmp_path):
    """The variables an install needed before phase 3 are still enough.

    House rule: a release must not need a new required environment variable
    (an operator may not be able to add env vars on upgrade). SECRET_KEY and DATABASE_PASSWORD
    were required before and are the only ones required now.
    """
    from config import Settings

    for name in (
        "TESTING",
        "HOPPYBREW_ADMIN_PASSWORD",
        "HOPPYBREW_ADMIN_USERNAME",
        "HOPPYBREW_ADMIN_EMAIL",
        "HOPPYBREW_ADMIN_RESET",
        "HOPPYBREW_DEMO_DATA",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SECRET_KEY", "k" * 48)
    monkeypatch.setenv("DATABASE_PASSWORD", "an-operator-chosen-db-pass")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))

    s = Settings()

    assert s.ADMIN_PASSWORD == ""
    assert s.ADMIN_USERNAME == "admin"
