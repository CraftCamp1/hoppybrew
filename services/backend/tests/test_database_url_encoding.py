"""DATABASE_PASSWORD may contain URL-special characters.

``Settings.DATABASE_URL`` used to paste the password into the URL as-is, so a
``/``, ``@``, ``:`` or ``#`` (``openssl rand -base64`` produces ``/`` and
``+``) broke the connection or pointed it at the wrong host. The user and the
password are now percent-encoded; a plain alphanumeric password gives exactly
the URL it gave before, so an existing install connects as it always did.
"""

import pytest
from sqlalchemy.engine import make_url


def _settings(monkeypatch, tmp_path, password, user="postgres"):
    from config import Settings

    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", "k" * 48)
    monkeypatch.setenv("DATABASE_USER", user)
    monkeypatch.setenv("DATABASE_PASSWORD", password)
    monkeypatch.setenv("DATABASE_HOST", "db")
    monkeypatch.setenv("DATABASE_PORT", "5432")
    monkeypatch.setenv("DATABASE_NAME", "hoppybrew_db")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    return Settings()


@pytest.mark.parametrize(
    "password",
    ["a/b@c:d#e", "x+y/z=", "with space%41", "p@ss:w/rd#1?&"],
)
def test_special_characters_survive_the_url(monkeypatch, tmp_path, password):
    url = make_url(_settings(monkeypatch, tmp_path, password).DATABASE_URL)
    assert url.password == password
    assert url.username == "postgres"
    assert url.host == "db"
    assert url.port == 5432
    assert url.database == "hoppybrew_db"


def test_a_plain_password_gives_the_same_url_as_before(monkeypatch, tmp_path):
    s = _settings(monkeypatch, tmp_path, "AbC123xyz789")
    assert s.DATABASE_URL == "postgresql+psycopg://postgres:AbC123xyz789@db:5432/hoppybrew_db"


def test_the_user_is_encoded_too(monkeypatch, tmp_path):
    url = make_url(_settings(monkeypatch, tmp_path, "pw", user="brew@er").DATABASE_URL)
    assert url.username == "brew@er" and url.host == "db"
