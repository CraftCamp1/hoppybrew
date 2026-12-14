"""Tests for the seed_data.py reset guard.

`seed_data.clear_database()` unconditionally DELETEs all recipes, batches, and
inventory. These tests lock in the safety gate that keeps `python seed_data.py`
from silently wiping a populated database unless the caller explicitly opts in
with `--reset` (and `--force` when data already exists).
"""

from sqlalchemy.orm import Session

import Database.Models as models
from seed_data import clearable_counts, parse_args, plan_clear
from seeds.seed_american_ipa import seed_american_ipa_recipe


EMPTY = {
    "recipes": 0,
    "batches": 0,
    "inventory fermentables": 0,
    "inventory hops": 0,
    "inventory yeasts": 0,
    "inventory misc": 0,
}

POPULATED = {**EMPTY, "recipes": 3, "batches": 1}


def test_no_reset_flag_never_clears():
    """Without --reset the database is never cleared, even if empty."""
    proceed, message = plan_clear(EMPTY, reset=False, force=False)
    assert proceed is False
    assert "--reset" in message

    proceed, message = plan_clear(POPULATED, reset=False, force=False)
    assert proceed is False


def test_reset_on_empty_db_proceeds():
    """--reset against an empty database is allowed."""
    proceed, message = plan_clear(EMPTY, reset=True, force=False)
    assert proceed is True
    assert "empty" in message.lower()


def test_reset_on_populated_db_refused_without_force():
    """--reset against a populated database is refused without --force."""
    proceed, message = plan_clear(POPULATED, reset=True, force=False)
    assert proceed is False
    assert "Refusing" in message
    # The message reports exactly what would be deleted.
    assert "3 recipes" in message
    assert "1 batches" in message
    assert "--force" in message


def test_reset_force_on_populated_db_proceeds():
    """--reset --force against a populated database is allowed."""
    proceed, message = plan_clear(POPULATED, reset=True, force=True)
    assert proceed is True
    assert "3 recipes" in message


def test_parse_args_defaults_are_safe():
    """Both flags default to False so the safe path is the default."""
    args = parse_args([])
    assert args.reset is False
    assert args.force is False

    args = parse_args(["--reset"])
    assert args.reset is True
    assert args.force is False

    args = parse_args(["--reset", "--force"])
    assert args.reset is True
    assert args.force is True


def test_clearable_counts_reflect_real_rows(db_session: Session):
    """clearable_counts() counts actual recipe rows in the database."""
    before = clearable_counts(db_session)
    assert before["recipes"] == 0

    seed_american_ipa_recipe()

    after = clearable_counts(db_session)
    assert after["recipes"] >= 1

    # A populated database must refuse a plain --reset, protecting the recipe.
    proceed, _ = plan_clear(after, reset=True, force=False)
    assert proceed is False
    # And the recipe is still present because nothing was deleted.
    assert db_session.query(models.Recipes).count() >= 1


def test_main_refuses_reset_on_populated_db_and_deletes_nothing(db_session: Session):
    """End to end: ``python seed_data.py --reset`` on a populated database.

    The tests above prove the decision (``plan_clear``); this one proves that
    ``main()`` obeys it - exit code 1, and every row that was there before is
    still there, with nothing seeded on top either.
    """
    from seed_data import main

    seed_american_ipa_recipe()
    before = clearable_counts(db_session)
    assert before["recipes"] == 1

    assert main(["--reset"]) == 1

    db_session.expire_all()
    assert clearable_counts(db_session) == before


def test_main_reset_force_clears_a_populated_db(db_session: Session):
    """The explicit opt-in still works: --reset --force replaces the data."""
    from seed_data import main

    seed_american_ipa_recipe()
    assert db_session.query(models.Recipes).filter(
        models.Recipes.name == "American IPA (BJCP 21A)"
    ).count() == 1

    assert main(["--reset", "--force"]) == 0

    db_session.expire_all()
    # The pre-existing recipe is gone and the sample dataset is in its place.
    assert db_session.query(models.Recipes).filter(
        models.Recipes.name == "American IPA (BJCP 21A)"
    ).count() == 0
    assert db_session.query(models.Recipes).count() > 0


def test_main_without_flags_keeps_existing_rows(db_session: Session):
    """The default run seeds on top of what is there and deletes nothing."""
    from seed_data import main

    seed_american_ipa_recipe()

    assert main([]) == 0

    db_session.expire_all()
    assert db_session.query(models.Recipes).filter(
        models.Recipes.name == "American IPA (BJCP 21A)"
    ).count() == 1
