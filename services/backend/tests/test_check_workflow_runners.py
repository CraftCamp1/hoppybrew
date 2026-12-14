"""CI never puts a fork's code on a self-hosted runner (release prep, phase 2).

Every job takes its runner from the repository variables HB_RUNNER /
HB_RUNNER_PINNED, defaulting to GitHub-hosted ``ubuntu-latest``, and a pull
request from a fork always gets ``ubuntu-latest``.
``scripts/ci/check_workflow_runners.py`` holds the two allowed ``runs-on``
expressions; these tests hold the repository's workflows to them.
"""

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "ci" / "check_workflow_runners.py"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"


@pytest.fixture(scope="module")
def checker():
    spec = importlib.util.spec_from_file_location("check_workflow_runners", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _workflow(runs_on, on="  pull_request:\n", permissions="permissions:\n  contents: read\n"):
    return (
        "name: X\n"
        "on:\n" + on + "\n" + permissions + "\n"
        "jobs:\n"
        "  build:\n"
        "    name: Build\n"
        f"    runs-on: {runs_on}\n"
        "    steps:\n"
        "      - run: echo hi # a comment\n"
    )


@pytest.mark.skipif(not WORKFLOWS.is_dir(), reason="no .github/workflows next to the backend")
def test_the_repository_workflows_are_fork_safe(checker):
    files, problems = checker.check_dir(WORKFLOWS)
    assert files, "no workflow files found"
    assert problems == []


def test_both_allowed_expressions_pass(checker):
    assert checker.check_text("a.yml", _workflow(checker.RUNS_ON_ANY)) == []
    assert checker.check_text("a.yml", _workflow(checker.RUNS_ON_PINNED)) == []


def test_the_expressions_send_fork_prs_to_github_hosted_runners(checker):
    for expression in checker.ALLOWED:
        assert expression.startswith(
            "${{ (github.event.pull_request && "
            "github.event.pull_request.head.repo.full_name != github.repository) "
            "&& 'ubuntu-latest' || fromJSON(vars."
        )
        assert expression.endswith("|| '\"ubuntu-latest\"') }}")


@pytest.mark.parametrize(
    "runs_on",
    [
        "[self-hosted, homelab]",
        "[self-hosted, hoppybrew]",
        "self-hosted",
        "ubuntu-latest",
        "${{ fromJSON(vars.HB_RUNNER || '\"ubuntu-latest\"') }}",
    ],
)
def test_any_other_runner_fails(checker, runs_on):
    problems = checker.check_text("a.yml", _workflow(runs_on))
    assert len(problems) == 1
    assert "job `build`" in problems[0]


def test_a_job_without_runs_on_fails(checker):
    text = _workflow(checker.RUNS_ON_ANY).replace("    runs-on:", "    # runs-on:")
    problems = checker.check_text("a.yml", text)
    assert problems == ["a.yml: job `build` has no `runs-on:` this check can see"]


@pytest.mark.parametrize(
    "on",
    [
        "  pull_request_target:\n",
        "  workflow_run:\n    workflows: [CI]\n",
    ],
)
def test_fork_privileged_triggers_fail(checker, on):
    problems = checker.check_text("a.yml", _workflow(checker.RUNS_ON_ANY, on=on))
    assert len(problems) == 1
    assert "fork code" in problems[0]


def test_a_trigger_named_only_in_a_comment_is_fine(checker):
    on = "  # never pull_request_target here\n  pull_request:\n"
    assert checker.check_text("a.yml", _workflow(checker.RUNS_ON_ANY, on=on)) == []


def test_missing_top_level_permissions_fails(checker):
    problems = checker.check_text("a.yml", _workflow(checker.RUNS_ON_ANY, permissions=""))
    assert len(problems) == 1
    assert "permissions" in problems[0]


def test_main_exit_codes(checker, tmp_path, capsys):
    assert checker.main(["x", str(tmp_path)]) == 1  # no files
    (tmp_path / "ok.yml").write_text(_workflow(checker.RUNS_ON_PINNED), encoding="utf-8")
    assert checker.main(["x", str(tmp_path)]) == 0
    (tmp_path / "bad.yml").write_text(_workflow("[self-hosted, homelab]"), encoding="utf-8")
    assert checker.main(["x", str(tmp_path)]) == 1
    assert "bad.yml" in capsys.readouterr().out
