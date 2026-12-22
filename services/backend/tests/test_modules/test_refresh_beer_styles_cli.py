"""`python -m tools.refresh_beer_styles`, the command run on a server (#438).

An operator runs this inside the app container after taking a dump, so the one
thing that must be certain is that ``--dry-run`` leaves the database exactly
as it found it.
"""

from pathlib import Path

import pytest

import Database.Models as models
from tools import refresh_beer_styles as cli

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BA_FIXTURE = FIXTURES / "ba_styles_2026.html"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Nothing in these tests may reach out to a guideline site."""

    def boom(url):
        raise AssertionError(f"the CLI tried to fetch {url}")

    monkeypatch.setattr("Services.style_scrapers.refresh.fetch_page", boom)


@pytest.fixture
def source(db_session):
    row = models.StyleGuidelineSource(
        name="Brewers Association 2025", year=2025, abbreviation="BA", is_active=True
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    return row


def _styles(db):
    return db.query(models.BeerStyle).all()


def test_dry_run_writes_nothing(source, db_session, capsys):
    exit_code = cli.main(
        ["--source", "ba", "--dry-run", "--from-file", f"ba={BA_FIXTURE}"]
    )
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Dry run" in output
    assert "Rolled back" in output
    assert "4 inserted" in output

    db_session.expire_all()
    assert _styles(db_session) == []
    assert db_session.get(models.StyleGuidelineSource, source.id).name == (
        "Brewers Association 2025"
    )


def test_a_real_run_commits(source, db_session, capsys):
    exit_code = cli.main(["--source", "ba", "--from-file", f"ba={BA_FIXTURE}"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Committed." in output

    db_session.expire_all()
    names = {style.name for style in _styles(db_session)}
    assert "New Zealand-Style India Pale Ale" in names
    assert db_session.get(models.StyleGuidelineSource, source.id).name == (
        "Brewers Association 2026"
    )


def test_dry_run_can_show_one_style_before_and_after(source, db_session, capsys):
    style = models.BeerStyle(
        guideline_source_id=source.id,
        name="New Zealand-Style India Pale Ale",
        is_custom=False,
    )
    db_session.add(style)
    db_session.commit()

    cli.main(
        [
            "--source",
            "ba",
            "--dry-run",
            "--from-file",
            f"ba={BA_FIXTURE}",
            "--show",
            "New Zealand-Style India Pale Ale",
        ]
    )
    output = capsys.readouterr().out

    assert "New Zealand-Style India Pale Ale" in output
    assert "before: (none)" in output
    assert "Color: Straw to gold" in output

    db_session.expire_all()
    assert db_session.get(models.BeerStyle, style.id).description is None


def test_a_refused_parse_exits_non_zero_without_writing(source, db_session, tmp_path, capsys):
    for index in range(20):
        db_session.add(
            models.BeerStyle(
                guideline_source_id=source.id,
                name=f"Style {index}",
                description="text we must keep",
                is_custom=False,
            )
        )
    db_session.commit()
    empty = tmp_path / "blocked.html"
    empty.write_text("<html><body>Just a moment...</body></html>", encoding="utf-8")

    exit_code = cli.main(["--source", "ba", "--from-file", f"ba={empty}"])
    output = capsys.readouterr().out

    assert exit_code == 1
    assert "FAILED" in output
    db_session.expire_all()
    assert len(_styles(db_session)) == 20
    assert all(style.description == "text we must keep" for style in _styles(db_session))


def test_force_writes_a_short_parse(source, db_session, capsys):
    for index in range(20):
        db_session.add(
            models.BeerStyle(
                guideline_source_id=source.id, name=f"Style {index}", is_custom=False
            )
        )
    db_session.commit()

    exit_code = cli.main(
        ["--source", "ba", "--force", "--from-file", f"ba={BA_FIXTURE}"]
    )

    assert exit_code == 0
    db_session.expire_all()
    assert len(_styles(db_session)) == 24


def test_from_file_wants_a_source_and_a_path(source):
    with pytest.raises(SystemExit):
        cli.main(["--source", "ba", "--from-file", str(BA_FIXTURE)])
    with pytest.raises(SystemExit):
        cli.main(["--source", "ba", "--from-file", f"nope={BA_FIXTURE}"])


def test_the_cider_styles_are_a_source_of_their_own(db_session, capsys):
    """Read from a file in the image: no page, so no network and no --from-file."""
    exit_code = cli.main(["--source", "bjcp_cider"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Refreshing: BJCP Cider 2025" in output
    assert "BJCP Cider 2025: 16 inserted" in output
    assert "Committed" in output
    db_session.expire_all()
    assert {style.beverage_type for style in _styles(db_session)} == {"cider"}
    assert len(_styles(db_session)) == 16

    assert cli.main(["--source", "bjcp_cider", "--dry-run"]) == 0
    assert "16 unchanged" in capsys.readouterr().out

    with pytest.raises(SystemExit):
        cli.main(["--source", "bjcp_cider", "--from-file", f"bjcp_cider={BA_FIXTURE}"])


def test_all_sources_includes_the_cider_styles(source, db_session, capsys):
    exit_code = cli.main(["--from-file", f"ba={BA_FIXTURE}", "--from-file", f"wbc={BA_FIXTURE}"])
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "BJCP Cider 2025: 16 inserted" in output
    db_session.expire_all()
    assert sum(style.beverage_type == "cider" for style in _styles(db_session)) == 16
