"""``python -m seeds`` lists and runs the built-in seeds and the plugins' alike."""

import pytest

from modules import plugins
from seeds.__main__ import main


class _Session:
    closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def registry(monkeypatch):
    monkeypatch.setattr(plugins, "_entry_points", lambda: [])
    registry = plugins.load_plugins(plugins_dir=None)
    staging = plugins.PluginRegistry(source="made_up")
    staging.add_seed("made_up_rows", lambda session: {"rows": 3}, description="Three made-up rows")
    registry._merge(staging)
    previous = plugins._REGISTRY
    plugins.set_registry(registry)
    yield registry
    plugins.set_registry(previous)


def test_the_built_in_seeds_are_registered(registry):
    assert {"american_ipa", "references", "yeast_strains"} <= {s.name for s in registry.seeds()}
    # The supplier seed named one install's own shops; it is a plugin's now.
    assert registry.seed("suppliers") is None
    assert all(s.source == "built-in" for s in registry.seeds() if s.name != "made_up_rows")


def test_list_shows_built_in_and_plugin_seeds(registry, capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "yeast_strains" in out
    assert "made_up_rows" in out and "[plugin made_up]" in out


def test_a_plugin_seed_runs_on_a_session_that_is_closed(registry, capsys):
    session = _Session()
    assert main(["made_up_rows"], session_factory=lambda: session) == 0
    assert "made_up_rows: {'rows': 3}" in capsys.readouterr().out
    assert session.closed


def test_an_unknown_seed_is_refused(registry, capsys):
    assert main(["nope"], session_factory=_Session) == 2
    assert "No seed called 'nope'" in capsys.readouterr().err
