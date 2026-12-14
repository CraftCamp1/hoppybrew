"""``scripts/smoke-app-image.sh`` survives a container that does not start (#396).

The script ran ``docker run -d`` bare under ``set -e``. When the daemon
hiccuped on a busy runner, the whole pull request went red with nothing but
"exit code 1", before a single check had looked at the image.

The script is run here for real, against a stand-in ``docker`` on ``PATH`` that
can be told to fail. Nothing is started: what is asserted is the control flow
(retry, then give up) and that a failure says what the container looked like.
Every later check "fails" against the stand-in, which is fine and beside the
point -- these tests look at how far the script got and what it printed.
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "smoke-app-image.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None, reason="the smoke script is a bash script"
)

# A ``docker`` that starts nothing. ``run`` fails the first STUB_RUN_FAILS_DB /
# STUB_RUN_FAILS_APP times for the container whose name ends in -db / -app;
# ``exec ... pg_isready`` answers STUB_DB_READY; ``inspect`` answers
# STUB_DB_RUNNING. Every call is appended to $STUB_DIR/calls.
STUB_DOCKER = r"""#!/usr/bin/env bash
echo "$*" >> "$STUB_DIR/calls"
cmd="$1"; shift
case "$cmd" in
  run)
    name=""; prev=""
    for arg in "$@"; do
      if [ "$prev" = "--name" ]; then name="$arg"; fi
      prev="$arg"
    done
    count_file="$STUB_DIR/runs-$name"
    n=$(( $(cat "$count_file" 2>/dev/null || echo 0) + 1 ))
    echo "$n" > "$count_file"
    case "$name" in
      *-db) fails="${STUB_RUN_FAILS_DB:-0}" ;;
      *) fails="${STUB_RUN_FAILS_APP:-0}" ;;
    esac
    if [ "$n" -le "$fails" ]; then
      echo "docker: Error response from daemon: stub refusal $n for $name" >&2
      exit 125
    fi
    echo "0123456789ab"
    ;;
  exec)
    case "$*" in
      *pg_isready*) [ "${STUB_DB_READY:-yes}" = "yes" ] || exit 2 ;;
    esac
    ;;
  inspect) echo "${STUB_DB_RUNNING:-true}" ;;
  logs) echo "stub log line from $1" ;;
  ps) echo "NAMES STATUS IMAGE" ;;
esac
exit 0
"""


@pytest.fixture
def run_smoke(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(STUB_DOCKER)
    docker.chmod(docker.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def run(**stub_env):
        env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "STUB_DIR": str(tmp_path),
            "SMOKE_NAME_PREFIX": "hb-stub",
            "SMOKE_RETRY_DELAY": "0",
            "SMOKE_DB_WAIT": "1",
            **stub_env,
        }
        result = subprocess.run(
            ["bash", str(SCRIPT), "image:under-test"],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        calls = (tmp_path / "calls").read_text().splitlines()
        return result, result.stdout + result.stderr, calls

    return run


def _runs(calls, name):
    return [c for c in calls if c.startswith("run ") and f"--name {name} " in c]


def test_a_docker_run_that_fails_once_is_retried(run_smoke):
    """The case from the issue: one refusal, then the daemon is fine."""
    _result, output, calls = run_smoke(STUB_RUN_FAILS_DB="1")

    assert "WARN: 'docker run' did not start hb-stub-db" in output
    assert "attempt 1 of 3 failed" in output
    assert len(_runs(calls, "hb-stub-db")) == 2
    # It went on to start the image and to run the checks.
    assert "== starting image:under-test" in output
    assert "== the API" in output
    assert "did not come up" not in output


def test_a_failed_start_says_what_the_container_looked_like(run_smoke):
    _result, output, calls = run_smoke(STUB_RUN_FAILS_DB="1")

    assert "docker ps -a for hb-stub-db" in output
    assert "docker logs hb-stub-db" in output
    assert "stub log line from hb-stub-db" in output
    # The half-made container is removed, or the retry could not reuse its name.
    first_run, second_run = [
        i for i, call in enumerate(calls) if call in _runs(calls, "hb-stub-db")
    ]
    assert any(
        call.startswith("rm -f hb-stub-db") for call in calls[first_run:second_run]
    )


def test_it_gives_up_after_three_attempts_and_says_no_check_ran(run_smoke):
    result, output, calls = run_smoke(STUB_RUN_FAILS_DB="99")

    assert result.returncode == 1
    assert len(_runs(calls, "hb-stub-db")) == 3
    assert "FAIL: the throwaway Postgres did not come up in 3 attempts." in output
    assert "No check has run" in output
    # Nothing after the start was attempted.
    assert "== starting image:under-test" not in output
    assert _runs(calls, "hb-stub-app") == []


def test_a_postgres_that_never_accepts_connections_is_bounded_and_reported(run_smoke):
    result, output, calls = run_smoke(STUB_DB_READY="no")

    assert result.returncode == 1
    assert "WARN: Postgres (hb-stub-db) was not accepting connections after 1s" in output
    assert "stub log line from hb-stub-db" in output
    assert len(_runs(calls, "hb-stub-db")) == 3
    assert "FAIL: the throwaway Postgres did not come up in 3 attempts." in output


def test_a_postgres_that_exited_is_not_waited_for(run_smoke):
    result, output, _calls = run_smoke(
        STUB_DB_READY="no", STUB_DB_RUNNING="false", SMOKE_DB_WAIT="600"
    )

    # With a 600 s wait per attempt this would time the test out if the exit
    # were not noticed.
    assert result.returncode == 1
    assert "WARN: Postgres (hb-stub-db) exited before it was ready" in output


def test_the_image_container_is_retried_the_same_way(run_smoke):
    result, output, calls = run_smoke(STUB_RUN_FAILS_APP="99")

    assert result.returncode == 1
    assert len(_runs(calls, "hb-stub-db")) == 1
    assert len(_runs(calls, "hb-stub-app")) == 3
    assert "FAIL: could not start a container from image:under-test in 3 attempts." in output
    assert "== the API" not in output


def test_a_clean_start_prints_no_warning(run_smoke):
    _result, output, calls = run_smoke()

    assert "WARN" not in output
    assert len(_runs(calls, "hb-stub-db")) == 1
    assert len(_runs(calls, "hb-stub-app")) == 1
    assert "== the API" in output
