"""What ``0106_tasting_journal`` does to a PostgreSQL schema and its rows.

A batch's tastings are untouched, up and down; a second run is harmless; the
downgrade deletes only the journal; and the database itself refuses what the
app would never write. Also here, because it needs a real server: the same
upload arriving twice at the same moment.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import io
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from PIL import Image
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import Database.Models as models
from config import settings
from modules import journal_photos, journal_service

from .chain import chain_head, chain_revisions
from .test_tastings_0105_postgres import (  # noqa: F401 - pg_engine is a fixture
    BACKEND,
    _alembic,
    needs_postgres,
    pg_engine,
)

REVISION = "0106_tasting_journal"


def _migration():
    path = BACKEND / "migrations" / "versions" / f"{REVISION}.py"
    spec = importlib.util.spec_from_file_location("migration_tasting_journal", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


def _dump(engine):
    """The columns, constraints and rows of ``tastings``."""
    insp = inspect(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT to_jsonb(t) FROM tastings t ORDER BY id")).scalars().all()
    return (
        {column["name"]: str(column["type"]) for column in insp.get_columns("tastings")},
        sorted(c["name"] for c in insp.get_check_constraints("tastings")),
        sorted(c["name"] for c in insp.get_unique_constraints("tastings")),
        sorted(insp.get_table_names()),
        rows,
    )


@pytest.fixture
def seeded(pg_engine):  # noqa: F811
    """One tasting of a batch, from before."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        conn.execute(text("INSERT INTO recipes (name, is_batch) VALUES ('R', true)"))
        conn.execute(text(
            "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, brewer, "
            "brew_date, status) SELECT id, 'B', 1, 20, 'T', now(), 'complete' FROM recipes"
        ))
        conn.execute(text(
            "INSERT INTO tastings (batch_id, rating, notes, created_at, updated_at) "
            "SELECT id, 70, 'Fine.', now(), now() FROM batches"
        ))
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_up_and_down_changes_nothing_for_a_batch(seeded):
    before = _dump(seeded)
    _alembic(seeded, "upgrade", REVISION)
    up = _dump(seeded)
    assert up[4][0]["notes"] == "Fine." and up[4][0]["client_id"] is None
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert _dump(seeded) == up
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _dump(seeded) == before
    # And a second downgrade is harmless.
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _dump(seeded) == before


@needs_postgres
def test_the_tables_are_what_the_models_say(seeded):
    _alembic(seeded, "upgrade", chain_head())
    insp = inspect(seeded)
    for model in (models.Tasting, models.TastingPhoto):
        table = model.__table__
        stored = {column["name"]: column for column in insp.get_columns(table.name)}
        assert set(stored) == set(table.columns.keys())
        for column in table.columns:
            assert stored[column.name]["nullable"] == column.nullable, column
            length = getattr(column.type, "length", None)
            assert getattr(stored[column.name]["type"], "length", None) == length, column
        checks = {c.name for c in table.constraints if (c.name or "").startswith("ck_")}
        assert {c["name"] for c in insp.get_check_constraints(table.name)} == checks


@needs_postgres
def test_the_downgrade_deletes_the_journal_and_says_so(seeded, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    _alembic(seeded, "upgrade", chain_head())
    with Session(seeded) as db:
        _upload(db, str(uuid.uuid4()), str(uuid.uuid4()))
        journal_service.save(db, None, str(uuid.uuid4()), {"drink_name": "Second"})
    with caplog.at_level(logging.WARNING):
        _alembic(seeded, "downgrade", PREVIOUS)
    assert [row["notes"] for row in _dump(seeded)[4]] == ["Fine."]
    assert "0106 downgrade: 2 journal entries are deleted; the files of 1 photo(s)" in caplog.text


@needs_postgres
def test_what_the_database_itself_guards(seeded):
    _alembic(seeded, "upgrade", chain_head())

    def add(**values):
        with Session(seeded) as db:
            db.add(models.Tasting(**values))
            db.commit()

    add(client_id="a", abv=5, ibu=0, beverage_type="cider", drink_again="maybe")
    for bad in (
        {"client_id": "a"}, {"beverage_type": "wine"}, {"drink_again": "?"},
        {"abv": 101}, {"abv": float("nan")}, {"ibu": -1},
    ):
        with pytest.raises(IntegrityError):
            add(**bad)
    with Session(seeded) as db:
        entry = db.query(models.Tasting).filter_by(client_id="a").one()
        photo = {"file": "journal/none/x.jpg", "width": 1, "height": 1, "size_bytes": 1}
        db.add(models.TastingPhoto(tasting_id=entry.id, client_id="p", kind="label", **photo))
        db.commit()
        db.add(models.TastingPhoto(tasting_id=entry.id, client_id="q", kind="selfie", **{**photo, "file": "y"}))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.execute(text("DELETE FROM tastings WHERE client_id = 'a'"))
        assert db.query(models.TastingPhoto).count() == 0


def _upload(db, entry_id, photo_id):
    out = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(out, format="JPEG")
    return journal_service.add_photo(
        db, None, entry_id, photo_id, "label", out.getvalue(), {"drink_name": "Pils"}
    )


@needs_postgres
def test_the_same_upload_several_times_at_once_is_one_entry(seeded, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    _alembic(seeded, "upgrade", chain_head())
    for _ in range(5):
        entry_id, photo_id, together = str(uuid.uuid4()), str(uuid.uuid4()), Barrier(4)

        def send(_n):
            with Session(seeded) as db:
                together.wait()
                return len(_upload(db, entry_id, photo_id).photos)

        with ThreadPoolExecutor(4) as pool:
            assert list(pool.map(send, range(4))) == [1, 1, 1, 1]
    with Session(seeded) as db:
        assert len(journal_service.entries_query(db, None).all()) == 5
        kept = {photo.file for photo in db.query(models.TastingPhoto)}
    on_disk = {str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*.jpg")}
    assert on_disk == kept | {journal_photos.thumb_of(file) for file in kept}
