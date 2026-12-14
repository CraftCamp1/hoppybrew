"""Every setting the app reads is documented in .env.example (release phase 3).

The root ``.env.example`` is the one reference for configuring HoppyBrew. These
tests keep it honest in both directions:

* every environment variable the backend, the Nuxt build or the compose files
  read is listed there, with a one-line description above it;
* every key in an example file is one the app actually reads (no stale knobs);
* the examples hold dummy values only: secrets are blank, so nothing works out
  of the box with a password everybody can read in the repo.
"""

import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parents[1]
FRONTEND = REPO / "services" / "nuxt3-shadcn"

ROOT_EXAMPLE = REPO / ".env.example"
BACKEND_EXAMPLES = [
    BACKEND / ".env.example",
    BACKEND / ".env.production.example",
]

# Read by tooling rather than configured by an operator.
NOT_SETTINGS = {
    "PYTEST_CURRENT_TEST",  # set by pytest itself
    "ALLOW_NON_SQLITE_TEST_DB",  # test-suite safety override (conftest)
}

# Read in a loop over a tuple (app_version.get_git_sha), which the scan below
# cannot see; test_indirect_reads_are_still_read keeps this list true.
INDIRECT_READS = {"GIT_SHA", "GIT_COMMIT", "SOURCE_COMMIT"}

_PY_READ = re.compile(
    r"""(?:getenv|environ\.get|_env_flag|_flag)\(\s*["']([A-Z][A-Z0-9_]{2,})["']"""
    r"""|["']([A-Z][A-Z0-9_]{2,})["']\s+(?:not\s+)?in\s+os\.environ"""
    r"""|^[A-Z_]*_ENV\s*=\s*["']([A-Z][A-Z0-9_]{2,})["']""",
    re.MULTILINE,
)
_TS_READ = re.compile(r"process\.env\.([A-Z][A-Z0-9_]{2,})")
_COMPOSE_READ = re.compile(r"\$\{([A-Z][A-Z0-9_]{2,})")
_KEY_LINE = re.compile(r"^#?\s?([A-Z][A-Z0-9_]{2,})=(.*)$")

# Personal or real-looking values that must never be in an example file.
FORBIDDEN = re.compile(
    r"bordoy|asbo|asbj|192\.168\.|10\.0\.0\.|\.ts\.net|gmail\.com|mimir|unraid",
    re.IGNORECASE,
)


def _backend_reads():
    names = set()
    for path in BACKEND.rglob("*.py"):
        rel = path.relative_to(BACKEND).parts
        if rel[0] in ("tests", "venv", ".venv") or "site-packages" in rel:
            continue
        for match in _PY_READ.finditer(path.read_text(encoding="utf-8")):
            names.add(next(g for g in match.groups() if g))
    return names - NOT_SETTINGS


def _frontend_reads():
    text = (FRONTEND / "nuxt.config.ts").read_text(encoding="utf-8")
    return set(_TS_READ.findall(text)) - {"NODE_ENV", "CI", "TZ"}


def _compose_reads():
    names = set()
    for path in REPO.glob("docker-compose*.yml"):
        names |= set(_COMPOSE_READ.findall(path.read_text(encoding="utf-8")))
    return names


def _documented(path):
    """``{key: (value, line_index)}`` for every ``KEY=`` or ``# KEY=`` line."""
    keys = {}
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        match = _KEY_LINE.match(line)
        if match:
            keys.setdefault(match.group(1), (match.group(2).strip(), index))
    return keys


def _all_reads():
    return _backend_reads() | _frontend_reads() | _compose_reads() | INDIRECT_READS


def test_indirect_reads_are_still_read():
    source = (BACKEND / "app_version.py").read_text(encoding="utf-8")
    for name in INDIRECT_READS:
        assert f'"{name}"' in source


def test_the_scan_finds_the_settings_we_know_about():
    """Guards the scanner itself: if the regexes rot, the other tests pass."""
    reads = _all_reads()
    for name in (
        "SECRET_KEY",
        "DATABASE_PASSWORD",
        "HOPPYBREW_ADMIN_PASSWORD",
        "LOG_FILE",
        "NUXT_PUBLIC_API_BASE_URL",
        "MAX_UPLOAD_SIZE",
    ):
        assert name in reads


def test_every_setting_is_in_the_root_example():
    documented = _documented(ROOT_EXAMPLE)
    missing = sorted(_all_reads() - set(documented))
    assert missing == [], f"read by the app but not in .env.example: {missing}"


def test_every_root_example_key_has_a_description():
    lines = ROOT_EXAMPLE.read_text(encoding="utf-8").splitlines()
    undocumented = []
    for key, (_value, index) in _documented(ROOT_EXAMPLE).items():
        above = index - 1
        # Several keys may share one description (DATABASE_HOST/PORT/...).
        while above >= 0 and _KEY_LINE.match(lines[above]):
            above -= 1
        if above < 0 or not lines[above].startswith("#") or not lines[above][1:].strip():
            undocumented.append(key)
    assert undocumented == [], f"no description line above: {undocumented}"


@pytest.mark.parametrize(
    "path", [ROOT_EXAMPLE, *BACKEND_EXAMPLES], ids=lambda p: p.name
)
def test_example_keys_are_all_real_settings(path):
    known = _all_reads()
    stale = sorted(set(_documented(path)) - known)
    assert stale == [], f"{path.name} lists keys nothing reads: {stale}"


@pytest.mark.parametrize(
    "path",
    [ROOT_EXAMPLE, *BACKEND_EXAMPLES],
    ids=lambda p: p.name,
)
def test_example_secrets_are_blank(path):
    """No example ships a value that would work as a password or key."""
    documented = _documented(path)
    for key in (
        "SECRET_KEY",
        "DATABASE_PASSWORD",
        "HOPPYBREW_ADMIN_PASSWORD",
        "SMTP_PASSWORD",
    ):
        if key in documented:
            assert documented[key][0] == "", f"{path.name}: {key} must be blank"


@pytest.mark.parametrize(
    "path",
    [ROOT_EXAMPLE, *BACKEND_EXAMPLES],
    ids=lambda p: p.name,
)
def test_example_files_hold_no_personal_values(path):
    found = FORBIDDEN.findall(path.read_text(encoding="utf-8"))
    assert found == [], f"{path.name}: {found}"


def test_the_root_example_says_what_is_required():
    text = ROOT_EXAMPLE.read_text(encoding="utf-8")
    assert "REQUIRED" in text and "OPTIONAL" in text
