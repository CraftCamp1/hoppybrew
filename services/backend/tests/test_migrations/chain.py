"""The current Alembic chain head, read from the chain itself.

Three test modules assert "startup reaches the head of the chain". Spelling the
head out as a literal in each of them makes every release that adds a revision
break three unrelated tests in a way that says nothing about the release -- it
happened to #219 T4's and the startup tests the moment the device-ingest release added `0052`.

The thing those tests actually mean is "wherever the chain ends", so that is
what this reads. A test that wants to pin *this* release's head by name still
says so explicitly, in the module for that release.
"""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def chain_head() -> str:
    """The single head of the migration chain.

    ``test_migration_chain.test_chain_has_exactly_one_head`` is what guarantees
    there is only one, so this asserts rather than guesses.
    """
    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    heads = ScriptDirectory.from_config(config).get_heads()
    assert len(heads) == 1, f"expected one head, found {sorted(heads)}"
    return heads[0]


def chain_revisions() -> list[str]:
    """Every revision id from the base to the head, in apply order.

    What a past release's module needs once it is no longer the head: "my
    revisions are still in the chain, and the chain still goes through them".
    Asserting the head *is* that release instead means every later release
    breaks it, which is the problem ``chain_head`` was written to avoid.
    """
    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(config)
    return [rev.revision for rev in script.walk_revisions("base", "heads")][::-1]
