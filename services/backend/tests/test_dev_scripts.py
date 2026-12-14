"""``start_frontend.sh`` starts the dev server with yarn (#250).

The frontend is a yarn project (``yarn.lock``, ``yarn install --frozen-lockfile``
in the Dockerfiles, the makefile and CI). The start script still ran ``npm run
dev``, which ignores ``yarn.lock`` and can resolve different versions.

The script is run for real against stand-in ``yarn`` and ``npm`` commands on
``PATH`` that only record how they were called.
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "start_frontend.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None, reason="the start script is a bash script"
)

STUB = """#!/usr/bin/env bash
echo "{name} $*" >> "$STUB_CALLS"
"""


def _run(tmp_path, env_extra=None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("yarn", "npm"):
        stub = bin_dir / name
        stub.write_text(STUB.format(name=name))
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    calls = tmp_path / "calls"
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "STUB_CALLS": str(calls),
        **(env_extra or {}),
    }
    result = subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    return calls.read_text().splitlines() if calls.exists() else []


def test_start_frontend_runs_the_dev_server_with_yarn(tmp_path):
    assert _run(tmp_path, {"FRONTEND_PORT": "3123"}) == [
        "yarn run dev --host 0.0.0.0 --port 3123"
    ]


def test_start_frontend_defaults_to_port_3000(tmp_path):
    assert _run(tmp_path) == ["yarn run dev --host 0.0.0.0 --port 3000"]
