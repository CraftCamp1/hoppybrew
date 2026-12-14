"""The startup lifespan is three named steps, and they are not swallowed (#219 T3).

The steps have their own unit tests (``tests/test_modules/test_schema_manager.py``,
``tests/test_modules/test_seed_catalog.py``,
``tests/test_modules/test_admin_account.py``); what is asserted here is the
wiring and the failure policy, which is the part that kept regressing.
"""

import inspect

import main
from modules.admin_account import ADMIN_NOT_REQUIRED
from modules.seed_catalog import RO_PROFILE_NAME

import Database.Models as models


def _lifespan_body() -> str:
    """The lifespan's code without its docstring.

    The docstring names what was removed and why, so it has to come out before
    asserting that those names are absent - otherwise the explanation of the
    cleanup would fail the test that checks the cleanup happened.
    """
    source = inspect.getsource(main.lifespan)
    return source.replace(main.lifespan.__doc__ or "", "")


def test_startup_ran_its_three_steps(client, db_session):
    """The ``client`` fixture enters the lifespan, so this is the real thing."""
    # 1. ensure_schema (SQLite -> create_all): the tables exist to be queried.
    assert db_session.query(models.WaterProfiles) is not None

    # 2. ensure_default_source_water: the water calculator has a source profile.
    assert (
        db_session.query(models.WaterProfiles)
        .filter(models.WaterProfiles.name == RO_PROFILE_NAME)
        .first()
        is not None
    )

    # 3. the admin step, with its answer recorded for /health. Auth is off in
    # the suite, so there is nothing to log in as and nothing wrong.
    assert client.app.state.admin_account_state == ADMIN_NOT_REQUIRED


def test_the_lifespan_does_not_swallow_failures():
    """No ``except Exception: logger.warning(...)`` on the boot path.

    Four of them used to wrap steps that must succeed, which meant a database
    that rejected the water seed, or an admin seed that raised, produced one
    warning line in a log nobody reads and an app that then behaved oddly for
    reasons invisible at the point of failure (#219 T3, item 5). Asserted on the
    source because that is the shape of the mistake: it is re-added by reflex
    when a step starts failing.
    """
    body = _lifespan_body()
    assert "except Exception" not in body
    assert "except" not in body


def test_the_startup_housekeeping_is_gone():
    """The three one-shot passes deleted in T3 must not come back.

    * the legacy ``create_all`` adoption - ran once on live, 2026-10-21;
    * the inventory-ledger bootstrap - a duplicate of archived revision
      ``0015_inv_to_ledger``; ``seed_data.py`` writes the ledger now;
    * the profile housekeeping - it deleted value-identical mash/fermentation
      profiles and re-pointed batches on **every** boot (#383). Measured as a
      0-row no-op on a restored live dump before it was deleted, but the
      objection was never the measurement: two profiles with the same schedule
      and different names is ordinary use of the feature.
    """
    body = _lifespan_body()
    for gone in (
        "adopt_legacy",
        "StockItem",
        "Inventory ledger empty",
        "consolidate_duplicate_profiles",
        "backfill_profile_names",
    ):
        assert gone not in body, f"{gone} left startup in #219 T3"

    # And the modules themselves are gone, not merely unreferenced.
    for module in ("modules.profile_backfill", "modules.profile_naming"):
        try:
            __import__(module)
        except ImportError:
            continue
        raise AssertionError(f"{module} was deleted in #219 T3 (#383)")
