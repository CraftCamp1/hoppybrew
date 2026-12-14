"""``scripts/check_versions.py`` sees every version source (#327).

The root ``package.json`` said 1.1.0 while ``VERSION`` said 1.1.1 and the
check printed "All version sources agree": it compared three of the four. It
now compares all of them and refuses a version source nobody listed.
"""

import importlib.util
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "check_versions.py"


@pytest.fixture(scope="module")
def check_versions():
    spec = importlib.util.spec_from_file_location("check_versions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def tree(tmp_path, check_versions):
    """A repo with nothing in it but agreeing version sources."""
    (tmp_path / "VERSION").write_text("2.3.4\n", encoding="utf-8")
    for consumer in check_versions.CONSUMERS:
        path = tmp_path / consumer
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.name == "package.json":
            path.write_text(
                json.dumps({"name": "x", "version": "2.3.4"}, indent=2) + "\n",
                encoding="utf-8",
            )
        else:
            path.write_text("2.3.4\n", encoding="utf-8")
    return tmp_path


def _drift(path: Path) -> None:
    if path.name == "package.json":
        data = json.loads(path.read_text(encoding="utf-8"))
        data["version"] = "2.3.3"
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    else:
        path.write_text("2.3.3\n", encoding="utf-8")


def test_this_repo_agrees_with_itself(check_versions, capsys):
    assert check_versions.main([]) == 0, capsys.readouterr().out


def test_the_root_package_json_is_one_of_the_sources(check_versions):
    """The blind spot itself, by name."""
    assert "package.json" in check_versions.CONSUMERS
    version = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    manifest = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    assert manifest["version"] == version


def test_agreeing_sources_pass(check_versions, tree, capsys):
    assert check_versions.main([], root=tree) == 0
    assert "agree: 2.3.4" in capsys.readouterr().out


def test_a_drift_in_any_one_source_fails(check_versions, tree, capsys):
    for consumer in check_versions.CONSUMERS:
        original = (tree / consumer).read_text(encoding="utf-8")
        _drift(tree / consumer)

        assert check_versions.main([], root=tree) == 1, consumer
        assert f"{consumer}: 2.3.3  <- mismatch" in capsys.readouterr().out

        (tree / consumer).write_text(original, encoding="utf-8")
    assert check_versions.main([], root=tree) == 0


def test_sync_rewrites_every_consumer_and_keeps_the_formatting(check_versions, tree):
    for consumer in check_versions.CONSUMERS:
        _drift(tree / consumer)
    (tree / "package.json").write_text(
        '{\n    "name": "x",\n    "version":   "2.3.3",\n    "private": true\n}\n',
        encoding="utf-8",
    )

    assert check_versions.main(["--sync"], root=tree) == 0
    assert check_versions.main([], root=tree) == 0
    assert (tree / "package.json").read_text(encoding="utf-8") == (
        '{\n    "name": "x",\n    "version":   "2.3.4",\n    "private": true\n}\n'
    )


def test_a_version_source_nobody_listed_fails(check_versions, tree, capsys):
    """The next blind spot: a new manifest with its own version."""
    extra = tree / "services" / "worker" / "package.json"
    extra.parent.mkdir(parents=True)
    extra.write_text('{"name": "worker", "version": "2.3.4"}\n', encoding="utf-8")

    assert check_versions.main([], root=tree) == 1
    out = capsys.readouterr().out
    assert "does not know about" in out
    assert "services/worker/package.json: 2.3.4" in out


def test_what_is_not_a_version_source_is_left_alone(check_versions, tree):
    # A dependency's manifest, build output, tool state.
    for ignored in ("services/nuxt3-shadcn/node_modules/vue", ".claude/worktrees/x"):
        directory = tree / ignored
        directory.mkdir(parents=True)
        (directory / "package.json").write_text(
            '{"name": "dep", "version": "9.9.9"}\n', encoding="utf-8"
        )
    # A manifest that declares no version.
    tools = tree / "tools"
    tools.mkdir()
    (tools / "package.json").write_text('{"private": true}\n', encoding="utf-8")

    assert check_versions.unlisted_sources(tree) == []
    assert check_versions.main([], root=tree) == 0
