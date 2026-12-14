"""Single source of truth for the backend's reported version (issue #131).

The canonical version lives in the repo-root ``VERSION`` file and is propagated
to ``services/backend/VERSION`` (read here) and the frontend ``package.json`` by
``scripts/check_versions.py --sync``. A CI guard fails the build on drift, so
the backend no longer reports a hand-edited version that diverges from the UI.
"""

import functools
import os
import subprocess
from datetime import datetime, timezone

_DIR = os.path.dirname(os.path.abspath(__file__))
_VERSION_FILE = os.path.join(_DIR, "VERSION")


@functools.lru_cache(maxsize=1)
def get_version() -> str:
    """Return the backend version (``APP_VERSION`` env overrides the file)."""
    env = os.getenv("APP_VERSION")
    if env and env.strip():
        return env.strip()
    try:
        with open(_VERSION_FILE, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return "0.0.0"


@functools.lru_cache(maxsize=1)
def get_git_sha() -> str:
    """Short git commit of the running build, or 'unknown'.

    Prefers build-time env vars (the working tree is usually absent in the
    deployed container) and falls back to ``git`` when available.
    """
    for env_key in ("GIT_SHA", "GIT_COMMIT", "SOURCE_COMMIT"):
        val = os.getenv(env_key)
        if val and val.strip():
            return val.strip()[:12]
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=_DIR,
            stderr=subprocess.DEVNULL,
        )
        return out.decode().strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def get_build_date() -> str:
    """Build date (``BUILD_DATE`` env), else today's date as a best effort."""
    val = os.getenv("BUILD_DATE")
    if val and val.strip():
        return val.strip()
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")
