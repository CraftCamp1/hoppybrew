"""Shape guards on the Alembic chain (#219, design note section 4).

These need no database. The third guard in the design note - ``alembic check``,
i.e. "the chain head and the models agree" - does need one, and runs in the
``migrations`` job of pr-validation.yml against a real PostgreSQL service.
"""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_DIR = Path(__file__).resolve().parents[2]

# Alembic creates ``alembic_version.version_num`` as VARCHAR(32). 0041 widens it
# to 64 on PostgreSQL, but a database whose version table was created by an
# older release - or by a narrow-by-default Alembic on another engine - is still
# out there, so shipped ids stay inside the original ceiling. #296 lost a
# revision to exactly this ("value too long for type character varying(32)").
MAX_REVISION_ID_LENGTH = 32

BASELINE_REVISION = "0040_baseline"


@pytest.fixture(scope="module")
def script_directory():
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return ScriptDirectory.from_config(config)


@pytest.fixture(scope="module")
def revisions(script_directory):
    return list(script_directory.walk_revisions())


def test_chain_has_exactly_one_head(script_directory):
    """Two heads mean `upgrade head` is ambiguous and the deploy is a coin toss.

    `main` has been single-headed throughout, but #296 is sitting on six
    sibling 0040 revisions, so this has teeth the moment that branch is rebased
    (T4).
    """
    heads = script_directory.get_heads()
    assert len(heads) == 1, (
        f"expected a single head, found {len(heads)}: {sorted(heads)}. "
        "Merge the branches or add a merge revision."
    )


def test_revision_ids_fit_the_version_num_column(revisions):
    too_long = {
        revision.revision: len(revision.revision)
        for revision in revisions
        if len(revision.revision) > MAX_REVISION_ID_LENGTH
    }
    assert not too_long, (
        f"revision ids longer than {MAX_REVISION_ID_LENGTH} characters: "
        f"{too_long}. alembic_version.version_num cannot hold them on a "
        "database created before 0041_schema_bookkeeping widened it."
    )


def test_the_baseline_is_the_only_base_revision(script_directory, revisions):
    """The archived chain must stay out of Alembic's search path.

    The 42 pre-#219 revisions live in ``migrations/versions_archive/``, which is
    outside ``script_location``'s versions directory. If any of them is moved
    back, the chain gains a second base and this fails - which is the signal
    that live's recorded revision and the chain have diverged again.
    """
    bases = [r.revision for r in revisions if r.down_revision is None]
    assert bases == [BASELINE_REVISION], (
        f"expected {BASELINE_REVISION!r} to be the only base revision, "
        f"found {bases}"
    )
    assert script_directory.get_base() == BASELINE_REVISION


def test_the_archived_chain_is_not_in_the_search_path(script_directory):
    archive = BACKEND_DIR / "migrations" / "versions_archive"
    assert archive.is_dir(), "the archived revisions should stay git-tracked"
    assert len(list(archive.glob("*.py"))) == 42

    versions_dir = Path(script_directory.versions)
    assert versions_dir.resolve() != archive.resolve()
    assert archive.resolve() not in [
        Path(location).resolve() for location in script_directory.version_locations or []
    ]
