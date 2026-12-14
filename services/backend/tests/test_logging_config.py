"""LOG_LEVEL and LOG_FILE take effect, from the environment or from .env (#620).

The logger used to be configured while ``config`` was being imported, before
``load_dotenv()`` ran, so a ``.env`` value for ``LOG_FILE`` never reached it;
and ``LOG_LEVEL`` was read into ``Settings`` but the logger was hard-coded to
INFO.

Logging is configured once per process, so every case runs in a fresh
interpreter. The ``.env`` cases copy ``config.py`` and ``logger_config.py``
into a scratch directory next to the ``.env`` they should find, so a
developer's own ``services/backend/.env`` can never leak into the result.
"""

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]

# Emits one record per level from an app logger, then reports what the root
# logger looks like and what Settings read.
PROBE = textwrap.dedent(
    """
    import json, logging, sys
    {imports}
    root = logging.getLogger()
    probe = logging.getLogger("probe620")
    probe.debug("probe-debug")
    probe.info("probe-info")
    probe.warning("probe-warning")
    for handler in root.handlers:
        handler.flush()
    from config import settings
    print(json.dumps({{
        "root_level": logging.getLevelName(root.level),
        "files": [h.baseFilename for h in root.handlers
                  if hasattr(h, "baseFilename")],
        "streams": [type(h).__name__ for h in root.handlers
                    if not hasattr(h, "baseFilename")],
        "formats": [h.formatter._fmt if h.formatter else None
                    for h in root.handlers],
        "settings_level": settings.LOG_LEVEL,
        "settings_file": settings.LOG_FILE,
    }}))
    """
)


# Variables the child must not inherit: the settings under test, and
# python-dotenv's own switches, so a .env is always read the same way.
_CONTROLLED = ("LOG_LEVEL", "LOG_FILE", "PYTHON_DOTENV_DISABLED")


def _clean_env(**overrides):
    """This process's environment, minus any logging settings of its own.

    Built from ``os.environ`` rather than from scratch: the interpreter may
    need inherited variables to start at all (on CI, setup-python's build
    needs ``LD_LIBRARY_PATH`` to find libpython).
    """
    env = os.environ.copy()
    for name in _CONTROLLED:
        env.pop(name, None)
    env.update(
        TESTING="1",
        TEST_DATABASE_URL="sqlite:///:memory:",
        PYTHONDONTWRITEBYTECODE="1",
    )
    env.update(overrides)
    return env


def _run(script_dir, env, imports="import config", cwd=None):
    script = script_dir / "probe620.py"
    script.write_text(PROBE.format(imports=imports))
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=cwd or script_dir,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    return report, proc.stderr


def _isolated_app(tmp_path, dotenv=None):
    """config.py + logger_config.py in a scratch dir, with an optional .env."""
    app = tmp_path / "app"
    app.mkdir()
    for name in ("config.py", "logger_config.py"):
        shutil.copy(BACKEND / name, app / name)
    if dotenv is not None:
        (app / ".env").write_text(dotenv)
    return app


def _logged(path):
    text = Path(path).read_text(encoding="utf-8")
    return {
        level: f"probe-{level}" in text
        for level in ("debug", "info", "warning")
    }


EXPECTED = {
    "DEBUG": {"debug": True, "info": True, "warning": True},
    "WARNING": {"debug": False, "info": False, "warning": True},
}


@pytest.mark.parametrize("level", ["DEBUG", "WARNING"])
def test_log_level_from_environment(tmp_path, level):
    app = _isolated_app(tmp_path)
    log_file = tmp_path / "env.log"
    report, stderr = _run(
        app, _clean_env(LOG_LEVEL=level, LOG_FILE=str(log_file))
    )

    assert report["root_level"] == level
    assert _logged(log_file) == EXPECTED[level]
    # The console says the same as the file.
    assert ("probe-debug" in stderr) is EXPECTED[level]["debug"]
    assert ("probe-info" in stderr) is EXPECTED[level]["info"]
    assert "probe-warning" in stderr


@pytest.mark.parametrize("level", ["DEBUG", "WARNING"])
def test_log_level_and_log_file_from_dotenv(tmp_path, level):
    # The .env names a file in a folder that does not exist yet, as
    # .env.example does (./logs/hoppybrew.log).
    app = _isolated_app(
        tmp_path, dotenv=f"LOG_LEVEL={level}\nLOG_FILE=logs/from-dotenv.log\n"
    )
    report, _ = _run(app, _clean_env())

    expected_file = str(app / "logs" / "from-dotenv.log")
    assert report["root_level"] == level
    assert report["files"] == [expected_file]
    assert report["settings_level"] == level
    assert os.path.abspath(app / report["settings_file"]) == expected_file
    assert _logged(expected_file) == EXPECTED[level]


def test_environment_beats_dotenv(tmp_path):
    app = _isolated_app(tmp_path, dotenv="LOG_LEVEL=DEBUG\n")
    log_file = tmp_path / "env.log"
    report, _ = _run(
        app, _clean_env(LOG_LEVEL="WARNING", LOG_FILE=str(log_file))
    )

    assert report["root_level"] == "WARNING"
    assert _logged(log_file) == EXPECTED["WARNING"]


def test_level_name_is_case_insensitive(tmp_path):
    app = _isolated_app(tmp_path)
    log_file = tmp_path / "env.log"
    report, _ = _run(app, _clean_env(LOG_LEVEL="debug", LOG_FILE=str(log_file)))

    assert report["root_level"] == "DEBUG"
    assert _logged(log_file) == EXPECTED["DEBUG"]


def test_default_level_is_info(tmp_path):
    app = _isolated_app(tmp_path)
    log_file = tmp_path / "env.log"
    report, _ = _run(app, _clean_env(LOG_FILE=str(log_file)))

    assert report["root_level"] == "INFO"
    assert _logged(log_file) == {"debug": False, "info": True, "warning": True}


def test_unknown_level_falls_back_to_info_and_says_so(tmp_path):
    app = _isolated_app(tmp_path)
    log_file = tmp_path / "env.log"
    report, _ = _run(app, _clean_env(LOG_LEVEL="LOUD", LOG_FILE=str(log_file)))

    assert report["root_level"] == "INFO"
    text = log_file.read_text(encoding="utf-8")
    assert "LOG_LEVEL" in text and "LOUD" in text


@pytest.mark.parametrize("level", ["DEBUG", "WARNING"])
def test_log_level_applies_when_the_whole_app_is_imported(tmp_path, level):
    """The real import order: main pulls in every router before config."""
    log_file = tmp_path / "app.log"
    report, _ = _run(
        tmp_path,
        _clean_env(
            LOG_LEVEL=level,
            LOG_FILE=str(log_file),
            PYTHONPATH=os.pathsep.join(
                p for p in (str(BACKEND), os.environ.get("PYTHONPATH")) if p
            ),
        ),
        imports="import main",
        cwd=BACKEND,
    )

    assert report["root_level"] == level
    assert report["files"] == [str(log_file)]
    # One console handler, and it is ours (timestamped).
    assert report["streams"] == ["StreamHandler"]
    assert all(f and "%(asctime)s" in f for f in report["formats"])
    assert _logged(log_file) == EXPECTED[level]


def test_console_only_records_never_reach_the_log_file(tmp_path):
    """The generated first-run admin password goes to the console only.

    The log file is what the Activity Log page shows, and it is kept on disk,
    so a record marked ``console_only`` must stay out of it (release phase 3).
    """
    app = tmp_path / "app"
    app.mkdir()
    shutil.copy(BACKEND / "logger_config.py", app / "logger_config.py")
    log_file = tmp_path / "logs" / "app.log"
    script = app / "probe_console_only.py"
    script.write_text(
        textwrap.dedent(
            """
            import logging
            from logger_config import get_logger
            log = get_logger("probe_console_only")
            log.warning("ordinary-line")
            log.warning("secret-line s3cr3t", extra={"console_only": True})
            for h in logging.getLogger().handlers:
                h.flush()
            """
        )
    )
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=app,
        env=_clean_env(LOG_FILE=str(log_file), LOG_LEVEL="INFO"),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    written = log_file.read_text(encoding="utf-8")
    assert "ordinary-line" in written
    assert "s3cr3t" not in written
    assert "s3cr3t" in proc.stderr
