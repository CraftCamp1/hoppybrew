"""Fail-fast on insecure default secrets (#214)."""
import pytest


def _fresh_settings():
    from config import Settings
    return Settings()


def test_default_secret_key_aborts_when_auth_enabled(monkeypatch):
    from config import DEFAULT_SECRET_KEY
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SECRET_KEY", DEFAULT_SECRET_KEY)
    monkeypatch.setenv("DATABASE_PASSWORD", "x")  # isolate the SECRET_KEY check
    with pytest.raises(ValueError, match="SECRET_KEY"):
        _fresh_settings()


def test_missing_database_password_aborts(monkeypatch):
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setenv("AUTH_ENABLED", "false")
    monkeypatch.setenv("SECRET_KEY", "a" * 48)
    monkeypatch.delenv("DATABASE_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="DATABASE_PASSWORD"):
        _fresh_settings()


def test_valid_secrets_ok(monkeypatch):
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SECRET_KEY", "b" * 48)
    monkeypatch.setenv("DATABASE_PASSWORD", "strongpw")
    s = _fresh_settings()
    assert s.SECRET_KEY == "b" * 48


def test_device_token_encryption_stays_deleted():
    """``utils/token_encryption.py`` is gone, and must not come back.

    It implemented PBKDF2+Fernet for device tokens behind a ``DEVICE_TOKEN_KEY``
    that fail-fasts on its built-in default -- and nothing outside this test
    ever imported it. Device tokens are now stored as SHA-256 digests
    (``utils/device_tokens.py``), which need no key at all, so the module has no
    column left to write and no caller. A dormant module that raises
    ``RuntimeError`` unless an environment variable is set is one import away
    from taking a deployment down for a feature that no longer exists: an
    operator may not be able to add env vars on upgrade.

    Replaces the old ``test_device_token_key_default_aborts``, which asserted
    that fail-fast worked. The security property it protected is now had by
    construction: there is no key to leave at its default.
    """
    with pytest.raises(ImportError):
        import utils.token_encryption  # noqa: F401


def test_device_tokens_need_no_environment_variable(monkeypatch):
    """Generating and verifying a device token works with a bare environment."""
    monkeypatch.delenv("DEVICE_TOKEN_KEY", raising=False)
    from utils.device_tokens import generate_token, hash_token, tokens_match

    token = generate_token()
    stored = hash_token(token)
    assert token not in stored  # the plaintext is not recoverable from the row
    assert len(stored) == 64
    assert tokens_match(token, stored)
    assert not tokens_match(token + "x", stored)


def test_wildcard_cors_with_credentials_aborts(monkeypatch):
    """``CORS_ORIGINS=*`` would let any site use the session cookie (#614).

    With credentials allowed, Starlette answers a ``*`` configuration by
    echoing whatever origin asks, preflights included. Any page on the web
    could then send a credentialed ``fetch`` with the CSRF header and read the
    answer. Bearer tokens were never ambient, so this did not matter before
    the cookie; now it is an open door, and starting up with it is refused.
    """
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SECRET_KEY", "b" * 48)
    monkeypatch.setenv("DATABASE_PASSWORD", "strongpw")
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, *")
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        _fresh_settings()

    monkeypatch.setenv("CORS_ALLOW_CREDENTIALS", "false")
    assert "*" in _fresh_settings().CORS_ORIGINS


def test_auth_cookie_secure_must_be_a_known_value(monkeypatch):
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "yes")
    with pytest.raises(ValueError, match="AUTH_COOKIE_SECURE"):
        _fresh_settings()
    monkeypatch.setenv("AUTH_COOKIE_SECURE", " TRUE ")
    assert _fresh_settings().AUTH_COOKIE_SECURE == "true"


# ---------------------------------------------------------------------------
# Placeholder secrets from the example files (release phase 4, H2)
# ---------------------------------------------------------------------------
# The example .env files are public. A SECRET_KEY copied from one of them is as
# good as none: anybody can mint an admin token with it. Startup refuses it the
# way it already refuses the built-in DEFAULT_SECRET_KEY. A placeholder
# DATABASE_PASSWORD only warns (an upgraded install must keep starting), and
# HOPPYBREW_ADMIN_PASSWORD is handled by the admin step, which never uses a
# placeholder or a too-short value (tests/test_modules/test_admin_account.py).

# Every SECRET_KEY placeholder an example file or doc has shipped, verbatim.
SHIPPED_SECRET_KEY_PLACEHOLDERS = [
    "CHANGE_ME_TO_A_RANDOM_48_BYTE_SECRET",  # .env.example
    "your_super_secret_jwt_key_change_this_in_production",  # backend/.env.example
    "<CHANGE_ME_GENERATE_RANDOM_32_CHAR_STRING>",  # .env.production.example
    "replace-me-with-48-random-chars-minimum-32",  # .env.preview.example
    "your-secret-key-at-least-32-characters-long",  # documents/AUTHENTICATION.md
]
SHIPPED_PASSWORD_PLACEHOLDERS = [
    "CHANGE_ME_TO_A_STRONG_PASSWORD",
    "change-me-please",
    "your_database_password",
    "<CHANGE_ME_STRONG_DATABASE_PASSWORD>",
    "replace-me",
]


def _good_env(monkeypatch):
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SECRET_KEY", "b" * 48)
    monkeypatch.setenv("DATABASE_PASSWORD", "strongpw")
    monkeypatch.delenv("HOPPYBREW_ADMIN_PASSWORD", raising=False)


@pytest.mark.parametrize("value", SHIPPED_SECRET_KEY_PLACEHOLDERS)
def test_placeholder_secret_key_aborts(monkeypatch, value):
    _good_env(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", value)
    with pytest.raises(ValueError, match="SECRET_KEY") as exc:
        _fresh_settings()
    # The message says how to make a real one, and never echoes the value.
    assert "token_urlsafe" in str(exc.value)
    assert value not in str(exc.value)


def test_placeholder_secret_key_aborts_whatever_its_case(monkeypatch):
    _good_env(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", "  change_me_to_a_random_48_byte_secret ")
    with pytest.raises(ValueError, match="SECRET_KEY"):
        _fresh_settings()


def test_placeholder_secret_key_aborts_even_with_auth_off(monkeypatch):
    """AUTH_ENABLED=false is a dev switch; flipping it back on must not
    silently start signing tokens with a published key."""
    _good_env(monkeypatch)
    monkeypatch.setenv("AUTH_ENABLED", "false")
    monkeypatch.setenv("SECRET_KEY", SHIPPED_SECRET_KEY_PLACEHOLDERS[0])
    with pytest.raises(ValueError, match="SECRET_KEY"):
        _fresh_settings()


@pytest.mark.parametrize("value", SHIPPED_PASSWORD_PLACEHOLDERS)
def test_placeholder_database_password_only_warns(monkeypatch, caplog, value):
    """An upgraded install with an old example DB password keeps starting."""
    import logging

    _good_env(monkeypatch)
    monkeypatch.setenv("DATABASE_PASSWORD", value)
    with caplog.at_level(logging.WARNING):
        s = _fresh_settings()
    assert s.DATABASE_PASSWORD == value
    assert "DATABASE_PASSWORD is a placeholder" in caplog.text
    assert value not in caplog.text


@pytest.mark.parametrize("value", SHIPPED_PASSWORD_PLACEHOLDERS + ["admin12"])
def test_settings_start_whatever_the_admin_password(monkeypatch, value):
    """Not a startup refusal: the admin step simply never uses such a value,
    so an existing install with a leftover one keeps starting."""
    _good_env(monkeypatch)
    monkeypatch.setenv("HOPPYBREW_ADMIN_PASSWORD", value)
    assert _fresh_settings().ADMIN_PASSWORD == value


@pytest.mark.parametrize(
    "value",
    [
        # What CI, the e2e script and the smoke script use: obviously not
        # production keys, but nobody copied them from an example either.
        "ci-migrations-nondefault-secret-key-32chars-min",
        "e2e-only-not-a-real-secret-key-abc123-0123456789",
        "smoke-only-not-a-real-secret-key-1765630000",
        # A token_urlsafe(48), and a 64-hex key.
        "Zb3Yh0dJm6sE2c3Qy9wN1Vt8uLk5Rp7Xa4Fg0Hj2Ko6Mn9Bv1Cx3Dz5Ew7Qr8Ts",
        "0123456789abcdef" * 4,
    ],
)
def test_real_looking_secret_keys_still_start(monkeypatch, value):
    _good_env(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", value)
    assert _fresh_settings().SECRET_KEY == value


def test_placeholder_secret_key_is_allowed_under_testing(monkeypatch):
    """TESTING=1 keeps the exemption the built-in default key already has."""
    _good_env(monkeypatch)
    monkeypatch.setenv("TESTING", "1")
    monkeypatch.setenv("SECRET_KEY", SHIPPED_SECRET_KEY_PLACEHOLDERS[0])
    _fresh_settings()


def test_every_example_file_secret_is_blank_or_refused():
    """If an example file grows a filled-in secret, this names it.

    Blank is fine: it means "you must set this" (SECRET_KEY then fails on the
    length check, the DB password on the not-set check, and a blank admin
    password gives a random first admin). A filled-in value must be one the
    startup check refuses (SECRET_KEY) or a placeholder the app never trusts.
    """
    import re
    from pathlib import Path
    from config import is_placeholder

    root = Path(__file__).resolve().parents[3]
    examples = [
        root / ".env.example",
        root / ".env.preview.example",
        root / "services" / "backend" / ".env.example",
        root / "services" / "backend" / ".env.production.example",
    ]
    present = [path for path in examples if path.is_file()]
    assert present, "no example env file found"
    pattern = re.compile(
        r"^#?\s*(SECRET_KEY|DATABASE_PASSWORD|HOPPYBREW_ADMIN_PASSWORD)=(.*)$", re.M
    )
    for path in present:
        for name, value in pattern.findall(path.read_text()):
            value = value.strip()
            assert not value or is_placeholder(value), f"{path.name}: {name}"
