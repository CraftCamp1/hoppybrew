"""The admin account startup step: seed, recover, or report (#219 T3).

Moved here from ``admin_seed.py`` at the top level so the lifespan is three
named calls into ``modules/`` and this concern has one home.

Two behaviours were already here and are unchanged:

1. **Seed** - if a password is configured and there is no admin yet, create the
   configured admin user.
2. **Reset** - the seed is intentionally idempotent and never changes an
   existing admin's password (so a UI password change isn't clobbered on
   restart). That makes lost admin credentials unrecoverable without DB access.
   Setting ``HOPPYBREW_ADMIN_RESET=true`` lets an operator force the configured
   admin's password/role/active flag from env on the next startup (then unset
   the flag).

Release phase 3 adds a fourth: **generate**. A brand-new install (auth
enforced, an EMPTY users table, no usable ``HOPPYBREW_ADMIN_PASSWORD``) gets an
admin with a random password, shown once in the container output in a banner
and never written to the log file the Activity Log reads. There is no fixed
default password anywhere, and a placeholder copied from an example file
(``change-me-please`` and friends) is never used as a password, nor is a value
shorter than the API's own 8-character floor (release phase 4). A database
that already has users is never touched by this step, which is why an existing
install notices nothing.

What #219 T3 added is the third behaviour: **report**. The old lifespan warned
whenever ``AUTH_ENABLED`` was set without ``HOPPYBREW_ADMIN_PASSWORD``, which is
exactly how live runs - its admin has existed in the database since 2026-07 and
the password env var is deliberately unset, so the warning was pure noise on
every single start, and noise on every start is how a real warning gets missed.

The condition that actually matters is narrower: auth is enforced and there is
**no active admin in the database at all**. Then nobody can log in, the auth
middleware answers 401 to everything, and there is no way in without an
operator setting the env var. ``ensure_admin_account`` reports that state as
``ADMIN_MISSING``; the lifespan stores it on ``app.state`` and ``/health``
answers ``degraded``.

It reports rather than refuses, deliberately, and the contrast with
``modules/schema_manager.ensure_schema`` is the reasoning. A wrong schema gets
*served* and poisons every migration after it, so refusing to start protects
data. A missing admin puts nothing at risk - the app is merely unusable - so
there is nothing to protect by staying down, and a container that refuses to
start can only explain itself through ``docker logs``, while ``/health`` is
public, unauthenticated and already polled by the frontend and by Docker's
HEALTHCHECK.
"""

from __future__ import annotations

import secrets
from typing import Optional

from Database.Models.users import Users, UserRole
from Database.Schemas.auth import MIN_PASSWORD_LENGTH
from auth import get_password_hash
from config import is_placeholder

# The states ``ensure_admin_account`` can report. Only ADMIN_MISSING is a
# problem; it is the one that reaches /health.
ADMIN_SEEDED = "seeded"
ADMIN_GENERATED = "generated"
ADMIN_RESET = "reset"
ADMIN_PRESENT = "present"
ADMIN_MISSING = "missing"
ADMIN_NOT_REQUIRED = "not_required"

# One string, shared by the log line, /health and their tests, so the operator
# reads the same sentence wherever they find it first.
ADMIN_MISSING_DETAIL = (
    "No active admin account exists and HOPPYBREW_ADMIN_PASSWORD is unset, so "
    "nobody can log in. Set HOPPYBREW_ADMIN_PASSWORD (and "
    "HOPPYBREW_ADMIN_RESET=true as well if the account exists but is disabled) "
    "and restart."
)


def has_active_admin(db) -> bool:
    """Is there at least one active admin to log in as?

    ``is_active`` is part of the question: a disabled admin cannot log in, so a
    database holding only disabled admins is in the state this step reports.
    """
    return (
        db.query(Users)
        .filter(Users.role == UserRole.admin, Users.is_active.is_(True))
        .first()
        is not None
    )


def another_active_admin_exists(db, exclude_user_id: int) -> bool:
    """Would an active admin still remain if ``exclude_user_id`` stopped being one?

    The question behind every refusal in ``PUT``/``DELETE /users/{id}`` (#436).
    Demoting, deactivating or deleting the last active admin produces exactly
    the ``ADMIN_MISSING`` state this module exists to describe -- nobody can log
    in, ``/health`` answers ``degraded``, and the only way back is an operator
    setting ``HOPPYBREW_ADMIN_PASSWORD``/``HOPPYBREW_ADMIN_RESET`` on the
    container and restarting it. On a self-hosted install with one admin that is
    a locked door, so the endpoints ask this first and answer 409 rather than
    letting the request through.

    ``is_active`` is part of the count for the same reason as in
    :func:`has_active_admin`: a disabled admin cannot log in, so it is not a way
    back in and must not be counted as one.
    """
    return (
        db.query(Users)
        .filter(
            Users.role == UserRole.admin,
            Users.is_active.is_(True),
            Users.id != exclude_user_id,
        )
        .first()
        is not None
    )


def unusable_admin_password(value: Optional[str]) -> Optional[str]:
    """Why a set ``HOPPYBREW_ADMIN_PASSWORD`` may not become a password.

    Returns None when it may (or when it is blank, which means "not set"),
    otherwise the reason, worded to follow "HOPPYBREW_ADMIN_PASSWORD is ".
    A placeholder from an example file is public; a value under
    ``MIN_PASSWORD_LENGTH`` is one the API itself refuses to store, and the
    environment must not be a way around that floor. Neither is a reason to
    refuse to start: the value is simply not used, so an existing install with
    a leftover value keeps starting exactly as before.
    """
    if not value:
        return None
    if is_placeholder(value):
        return "an example placeholder, not a password"
    if len(value) < MIN_PASSWORD_LENGTH:
        return f"shorter than {MIN_PASSWORD_LENGTH} characters"
    return None


def _generated_password() -> str:
    """A strong random password: 24 URL-safe characters (144 bits)."""
    return secrets.token_urlsafe(18)


def _banner(username: str, password: str) -> str:
    rule = "=" * 72
    return (
        f"\n{rule}\n"
        "  HoppyBrew first run: an admin account was created for you.\n"
        f"    username: {username}\n"
        f"    password: {password}\n"
        "  This password is shown ONCE and is not stored anywhere readable.\n"
        "  Sign in and change it under My Account (/account). To choose it\n"
        "  yourself instead, set HOPPYBREW_ADMIN_PASSWORD before the first start.\n"
        f"{rule}"
    )


def generate_first_admin(db, settings, auth_enforced: bool, logger=None):
    """On a brand-new install, create the admin with a random password.

    Only when auth is enforced, the users table is EMPTY and no usable
    ``HOPPYBREW_ADMIN_PASSWORD`` is configured. Returns ``ADMIN_GENERATED`` or
    ``None``. The banner is logged once at WARNING with ``console_only`` set,
    so the file handler (and with it the Activity Log page) never sees it.
    """
    if not auth_enforced:
        return None
    unusable = unusable_admin_password(settings.ADMIN_PASSWORD)
    if settings.ADMIN_PASSWORD and unusable is None:
        return None
    if db.query(Users).first() is not None:
        return None

    if unusable and logger:
        logger.warning(
            "HOPPYBREW_ADMIN_PASSWORD is %s; ignoring it and generating a "
            "random one.",
            unusable,
        )
    password = _generated_password()
    db.add(
        Users(
            username=settings.ADMIN_USERNAME,
            email=settings.ADMIN_EMAIL,
            hashed_password=get_password_hash(password),
            role=UserRole.admin,
            is_active=True,
        )
    )
    db.commit()
    if logger:
        logger.warning(
            "%s",
            _banner(settings.ADMIN_USERNAME, password),
            extra={"console_only": True, "generated_password": password},
        )
    return ADMIN_GENERATED


def seed_or_reset_admin(db, settings, logger=None):
    """Create the initial admin, or reset it when HOPPYBREW_ADMIN_RESET is set.

    Returns "seeded", "reset", or "noop". A placeholder password copied from
    an example file, or one shorter than the API's floor, is treated as no
    password: it neither seeds nor resets.
    """
    if not settings.ADMIN_PASSWORD:
        return "noop"
    unusable = unusable_admin_password(settings.ADMIN_PASSWORD)
    if unusable:
        if logger and getattr(settings, "ADMIN_RESET", False):
            logger.error(
                "HOPPYBREW_ADMIN_RESET is set but HOPPYBREW_ADMIN_PASSWORD is "
                "%s; nothing was reset. Set a password of at least %d characters.",
                unusable,
                MIN_PASSWORD_LENGTH,
            )
        return "noop"

    existing = (
        db.query(Users).filter(Users.username == settings.ADMIN_USERNAME).first()
    )
    has_admin = db.query(Users).filter(Users.role == UserRole.admin).first()

    # First-run seed: only when there's no admin and the name is free.
    if has_admin is None and existing is None:
        db.add(
            Users(
                username=settings.ADMIN_USERNAME,
                email=settings.ADMIN_EMAIL,
                hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                role=UserRole.admin,
                is_active=True,
            )
        )
        db.commit()
        if logger:
            logger.info("Seeded initial admin user '%s'", settings.ADMIN_USERNAME)
        return ADMIN_SEEDED

    # Recovery: force the configured admin's credentials from env.
    if existing is not None and getattr(settings, "ADMIN_RESET", False):
        existing.hashed_password = get_password_hash(settings.ADMIN_PASSWORD)
        existing.role = UserRole.admin
        existing.is_active = True
        db.commit()
        if logger:
            logger.warning(
                "HOPPYBREW_ADMIN_RESET set: reset password/role for admin user "
                "'%s'. Unset HOPPYBREW_ADMIN_RESET after recovery.",
                settings.ADMIN_USERNAME,
            )
        return ADMIN_RESET

    return "noop"


def ensure_admin_account(db, settings, auth_enforced: bool, logger=None) -> str:
    """Seed or recover the admin if asked to, then report what is in the database.

    Returns one of ``ADMIN_SEEDED``, ``ADMIN_RESET``, ``ADMIN_GENERATED``,
    ``ADMIN_PRESENT``, ``ADMIN_MISSING`` or ``ADMIN_NOT_REQUIRED``.

    The report is read off the database *after* the seed step rather than off
    the branch that ran, which is what makes "password set, but the configured
    admin is disabled and no other active admin exists" come out as
    ``ADMIN_MISSING`` instead of a silent "noop". Nobody can log in in that
    state either.

    A failure here is not caught: it stops startup. This runs immediately after
    a migration that just succeeded, so a database error or a hashing error is a
    defect rather than an environmental quirk, and the old
    ``except Exception: logger.warning("Admin user seed skipped")`` turned
    exactly that into a line nobody reads.
    """
    result = seed_or_reset_admin(db, settings, logger=logger)
    if result in (ADMIN_SEEDED, ADMIN_RESET):
        return result

    generated = generate_first_admin(db, settings, auth_enforced, logger=logger)
    if generated is not None:
        return generated

    if has_active_admin(db):
        return ADMIN_PRESENT

    if not auth_enforced:
        # Auth is off (or TESTING=1): the API is open, so there is nothing to
        # log in as and nothing wrong.
        return ADMIN_NOT_REQUIRED

    if logger:
        logger.error("%s", ADMIN_MISSING_DETAIL)
    return ADMIN_MISSING
