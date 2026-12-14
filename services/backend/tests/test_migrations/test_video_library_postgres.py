"""What ``0087_video_library`` does to a PostgreSQL schema (#560).

``0087`` adds six tables and changes nothing else. Worth proving on a real
server:

- the six tables arrive, and the downgrade removes exactly them;
- a second upgrade and a second downgrade are harmless;
- the constraints PostgreSQL enforces: one state row per (video, user), a
  rating of 1-5 only, a known status only, and the foreign key to the
  reserved table name ``"user"`` cascading when the account is deleted;
- deleting a video row takes its memberships and states with it (the sync
  never deletes videos, but the database must still be consistent if
  someone does).

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #560 "
    "video library migration tests",
)

VIDEO_LIBRARY = "0087_video_library"
PREVIOUS_HEAD = "0086_profile_owners"
CHAIN_HEAD = chain_head()
TABLES = {
    "video_library_config",
    "video_channels",
    "video_playlists",
    "videos",
    "video_playlist_items",
    "video_user_state",
}


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_videos_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    engine = create_engine(admin_url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": name},
            )
            conn.execute(text('DROP DATABASE IF EXISTS "%s"' % name))
        admin.dispose()


def _alembic(engine, command_name, revision):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2]
    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(backend / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def _tables(engine) -> set:
    return set(inspect(engine).get_table_names())


@pytest.fixture
def upgraded(pg_engine):
    _alembic(pg_engine, "upgrade", VIDEO_LIBRARY)
    with pg_engine.begin() as conn:
        user_id = conn.execute(
            text(
                'INSERT INTO "user" (username, email, hashed_password, role, is_active, '
                "is_verified) VALUES ('ann', 'ann@example.test', 'x', 'viewer', true, "
                "false) RETURNING id"
            )
        ).scalar()
        channel_id = conn.execute(
            text(
                "INSERT INTO video_channels (handle, position, enabled) "
                "VALUES ('@DavidHeathHomebrew', 0, true) RETURNING id"
            )
        ).scalar()
        video_id = conn.execute(
            text(
                "INSERT INTO videos (youtube_video_id, channel_id, title, is_available) "
                "VALUES ('abc123def45', :c, 'Mash basics', true) RETURNING id"
            ),
            {"c": channel_id},
        ).scalar()
        playlist_id = conn.execute(
            text(
                "INSERT INTO video_playlists (channel_id, youtube_playlist_id, title, "
                "position, is_available) VALUES (:c, 'PL1', 'Basics', 0, true) RETURNING id"
            ),
            {"c": channel_id},
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO video_playlist_items (playlist_id, video_id, position) "
                "VALUES (:p, :v, 0)"
            ),
            {"p": playlist_id, "v": video_id},
        )
    return pg_engine, user_id, video_id


def _insert_state(conn, video_id, user_id, status="unwatched", rating=None):
    conn.execute(
        text(
            "INSERT INTO video_user_state (video_id, user_id, status, position_seconds, "
            "favourite, watch_later, rating) VALUES (:v, :u, :s, 0, false, false, :r)"
        ),
        {"v": video_id, "u": user_id, "s": status, "r": rating},
    )


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0087`` follows ``0086_profile_owners`` directly, with nothing
    wedged in.

    This was the head tripwire until ``0088_drop_inv_txn_created_by`` (#446)
    went on top; the tripwire now lives in ``test_inv_txn_created_by_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, VIDEO_LIBRARY]
    assert revisions.index(VIDEO_LIBRARY) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the tables
# --------------------------------------------------------------------------


def test_upgrade_adds_six_tables_and_the_downgrade_removes_them(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    before = _tables(pg_engine)
    assert not (before & TABLES)

    _alembic(pg_engine, "upgrade", VIDEO_LIBRARY)
    assert _tables(pg_engine) == before | TABLES

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _tables(pg_engine) == before


def test_running_it_twice_is_harmless(pg_engine):
    _alembic(pg_engine, "upgrade", VIDEO_LIBRARY)
    with pg_engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :p"), {"p": PREVIOUS_HEAD})
    _alembic(pg_engine, "upgrade", VIDEO_LIBRARY)
    assert TABLES <= _tables(pg_engine)

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": VIDEO_LIBRARY})
    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert not (_tables(pg_engine) & TABLES)


# --------------------------------------------------------------------------
# the constraints
# --------------------------------------------------------------------------


def test_one_state_row_per_video_and_user(upgraded):
    engine, user_id, video_id = upgraded
    with engine.begin() as conn:
        _insert_state(conn, video_id, user_id)
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            _insert_state(conn, video_id, user_id)


@pytest.mark.parametrize("rating", [0, 6])
def test_a_rating_outside_one_to_five_is_refused(upgraded, rating):
    engine, user_id, video_id = upgraded
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            _insert_state(conn, video_id, user_id, rating=rating)


def test_an_unknown_status_is_refused(upgraded):
    engine, user_id, video_id = upgraded
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            _insert_state(conn, video_id, user_id, status="paused")


def test_deleting_the_account_deletes_its_watch_state(upgraded):
    engine, user_id, video_id = upgraded
    with engine.begin() as conn:
        _insert_state(conn, video_id, user_id, status="watched", rating=5)
        conn.execute(text('DELETE FROM "user" WHERE id = :u'), {"u": user_id})
        left = conn.execute(text("SELECT count(*) FROM video_user_state")).scalar()
    assert left == 0


def test_deleting_a_video_takes_its_memberships_and_states(upgraded):
    engine, user_id, video_id = upgraded
    with engine.begin() as conn:
        _insert_state(conn, video_id, user_id)
        conn.execute(text("DELETE FROM videos WHERE id = :v"), {"v": video_id})
        items = conn.execute(text("SELECT count(*) FROM video_playlist_items")).scalar()
        states = conn.execute(text("SELECT count(*) FROM video_user_state")).scalar()
    assert (items, states) == (0, 0)


def test_the_downgrade_says_how_much_user_state_it_drops(upgraded, caplog):
    engine, user_id, video_id = upgraded
    with engine.begin() as conn:
        _insert_state(conn, video_id, user_id, status="watched")
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(engine, "downgrade", PREVIOUS_HEAD)
    assert "dropping 1 video watch-state row" in caplog.text
