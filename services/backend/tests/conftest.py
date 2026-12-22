import os

# -----------------------------------------------------------------------------
# CRITICAL SAFETY: tests must never touch the dev database.
# -----------------------------------------------------------------------------
# Configure the test environment BEFORE importing any project modules so Pydantic
# settings and the database layer see the correct values at import time.
os.environ["TESTING"] = "1"
os.environ["TEST_DATABASE_URL"] = "sqlite:///:memory:"
# Force DATABASE_URL to the test database (do not use setdefault).
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
# The router-level auth guards (issue #217) are gated on AUTH_ENABLED, so the
# existing suite runs unauthenticated with them disabled; tests that exercise
# enforcement (tests/test_authz.py) flip settings.AUTH_ENABLED True themselves.
os.environ["AUTH_ENABLED"] = "false"
# No test fetches the public recipe collection: off here, and the tests of it
# (test_shared_recipes*.py) switch it on with a stand-in for the network.
os.environ["HOPPYBREW_SHARED_RECIPES_URL"] = ""

import importlib
import logging
import pkgutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

import Database.Models
from database import Base, get_db, get_session_local, initialize_database
from main import app
from Database.timestamps import utc_now


logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)
logger.debug("TESTING=%s TEST_DATABASE_URL=%s", os.environ["TESTING"], os.environ["TEST_DATABASE_URL"])


def _import_all_model_modules(package):
    """Recursively import all modules under the given package."""
    for _, module_name, is_pkg in pkgutil.walk_packages(
        package.__path__, package.__name__ + "."
    ):
        module = importlib.import_module(module_name)
        if is_pkg and hasattr(module, "__path__"):
            _import_all_model_modules(module)


# Ensure all model modules load so Base.metadata sees every table.
_import_all_model_modules(Database.Models)


# Initialize the shared test engine (must be SQLite in-memory).
engine = initialize_database()
logger.debug("Test engine url: %s", engine.url)

# Refuse to run if the test engine isn't SQLite, unless explicitly overridden.
if engine.url.drivername != "sqlite" and os.getenv("ALLOW_NON_SQLITE_TEST_DB") != "1":
    raise RuntimeError(
        f"Refusing to run tests against non-SQLite database: {engine.url}. "
        "Set ALLOW_NON_SQLITE_TEST_DB=1 to override (dangerous)."
    )

SessionLocal = get_session_local()


def _ensure_tables_exist():
    """Ensure all tables are loaded into metadata and created for the test engine."""
    _import_all_model_modules(Database.Models)
    Base.metadata.create_all(bind=engine, checkfirst=True)
    inspector = inspect(engine)
    created_tables = inspector.get_table_names()
    logger.info(
        "ensure_tables_exist: tables=%s user_present=%s",
        len(created_tables),
        "user" in created_tables,
    )


def override_get_db():
    _ensure_tables_exist()
    logger.info("override_get_db invoked; engine=%s url=%s", engine, engine.url)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="function", autouse=True)
def setup_and_teardown():
    # Every test starts on the test database, whatever an earlier test left in
    # ``dependency_overrides`` (#662). Before, an override left behind was
    # kept, and a test that sent requests without the ``client`` fixture went
    # to that database instead. A test that needs another session installs it
    # itself, after this has run; teardown puts back what was there.
    previous_override = app.dependency_overrides.get(get_db)
    logger.info(
        "setup_and_teardown: existing override=%s",
        previous_override.__name__ if previous_override else None,
    )
    logger.info("setup_and_teardown: engine url=%s", engine.url)
    app.dependency_overrides[get_db] = override_get_db

    _ensure_tables_exist()
    Base.metadata.create_all(bind=engine, checkfirst=True)

    yield

    Base.metadata.drop_all(bind=engine)

    if previous_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_override


#: The API router is mounted under /api and nowhere else (#378). ``client``
#: carries that prefix in its base URL -- httpx prepends it to a relative path
#: -- so a test writes the path the endpoint module declares
#: (``client.get("/recipes")``) and the request goes to ``/api/recipes``.
#: A test that hardcodes ``/api/...`` on this client would ask for
#: ``/api/api/...`` and get a 404; use ``root_client`` for a path given in full.
API_BASE_URL = "http://testserver/api"


def api_client(**kwargs) -> TestClient:
    """A ``TestClient`` whose relative paths resolve under ``/api``."""
    return TestClient(app, base_url=API_BASE_URL, **kwargs)


@pytest.fixture(scope="function")
def client():
    app.dependency_overrides[get_db] = override_get_db
    _ensure_tables_exist()
    with api_client() as c:
        yield c


@pytest.fixture(scope="function")
def root_client():
    """A client with no prefix, for what lives outside ``/api``.

    That is ``/`` and ``/health`` (defined on the app itself), the docs paths,
    and any test whose point is the full URL -- the public-path allowlist, or
    that a root spelling of an API route is gone.
    """
    app.dependency_overrides[get_db] = override_get_db
    _ensure_tables_exist()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def sample_batch(client, db_session):
    """Create a sample batch for testing"""
    from Database.Models.recipes import Recipes
    from Database.Models.batches import Batches

    recipe = Recipes(
        name="Test IPA",
        version=1,
        type="All Grain",
        brewer="Test Brewer",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
        efficiency=75.0,
    )
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)

    batch = Batches(
        recipe_id=recipe.id,
        batch_name="Test Batch IPA",
        batch_number=1,
        batch_size=20.0,
        brewer="Test Brewer",
        brew_date=utc_now(),
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db_session.add(batch)
    db_session.commit()
    db_session.refresh(batch)

    return {
        "id": batch.id,
        "recipe_id": recipe.id,
        "batch_name": batch.batch_name,
        "batch_number": batch.batch_number,
    }
