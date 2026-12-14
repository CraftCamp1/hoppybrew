"""What the published app image promises about itself (release phase 4).

The image is pulled by people who will never read the Dockerfile, so the
security-relevant parts of it are pinned here as text checks:

- every base image is pinned by digest, so a rebuild cannot silently pick up
  a different image, and a base update is a reviewed change (Dependabot
  proposes the new digest);
- the Python stages are on one base, so the wheels built in one load in the
  other;
- the app runs as ``app`` with uid/gid **1000**, written out rather than left
  to ``useradd``: every existing uploads bind mount is owned by 1000, and a
  base image that already had a uid-1000 user would otherwise move ``app``
  to 1001 and lock it out of its own files;
- ``/home/app/uploads`` exists in the image, owned by ``app``. Docker gives a
  new, empty named volume the owner of the directory it is mounted on; with
  no directory in the image the volume came up owned by root and every
  upload failed with "Permission denied" (measured on the 13 Dec image);
- a healthcheck, and no secret-looking ``ENV``/``ARG`` baked in.
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = REPO_ROOT / "Dockerfile"


def _instructions():
    """``(INSTRUCTION, arguments)`` per Dockerfile instruction, comments and
    line continuations resolved."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    lines = []
    current = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not current and (not line or line.startswith("#")):
            continue
        if line.startswith("#"):
            continue
        if line.endswith("\\"):
            current += line[:-1] + " "
            continue
        current += line
        lines.append(current)
        current = ""
    result = []
    for line in lines:
        keyword, _, rest = line.partition(" ")
        result.append((keyword.upper(), rest.strip()))
    return result


def _stages():
    """``{stage name: [(INSTRUCTION, args), ...]}`` plus each stage's base."""
    stages = {}
    bases = {}
    name = None
    for keyword, rest in _instructions():
        if keyword == "FROM":
            parts = rest.split()
            image = parts[0]
            name = parts[2] if len(parts) >= 3 and parts[1].upper() == "AS" else image
            stages[name] = []
            bases[name] = image
            continue
        stages[name].append((keyword, rest))
    return stages, bases


def test_every_base_image_is_pinned_by_digest():
    _, bases = _stages()
    assert bases, "no FROM found"
    for stage, image in bases.items():
        assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", image), (
            f"stage {stage}: {image} is not tag@sha256:digest"
        )


def test_the_python_stages_share_one_base():
    _, bases = _stages()
    assert bases["builder"] == bases["production"]
    assert bases["production"].startswith("python:3.12.")


def test_the_runtime_base_is_current_debian():
    """Debian 12.9 (the 3.12.8 base) carried 6 CRITICAL / 138 HIGH CVEs in
    Trivy on 13 Dec 2026; the slim-trixie base is Debian 13."""
    _, bases = _stages()
    assert "-slim-trixie@" in bases["production"]


def test_the_app_user_is_uid_and_gid_1000():
    stages, _ = _stages()
    runs = " ".join(args for kw, args in stages["production"] if kw == "RUN")
    assert re.search(r"groupadd\b[^&;]*--gid 1000\b[^&;]*\bapp\b", runs), runs
    assert re.search(r"useradd\b[^&;]*--uid 1000\b", runs), runs
    assert re.search(r"useradd\b[^&;]*--gid 1000\b", runs), runs


def test_the_image_runs_as_app_not_root():
    stages, _ = _stages()
    users = [args for kw, args in stages["production"] if kw == "USER"]
    assert users and users[-1] == "app"


def test_the_uploads_directory_exists_and_belongs_to_app():
    """Created after ``USER app``, so it is app's, before anything mounts it."""
    stages, _ = _stages()
    production = stages["production"]
    user_at = max(i for i, (kw, args) in enumerate(production) if kw == "USER" and args == "app")
    later_runs = [args for kw, args in production[user_at + 1:] if kw == "RUN"]
    assert any(
        re.search(r"mkdir -p\b.*(/home/app/uploads|\buploads\b)", args) for args in later_runs
    ), later_runs


def test_there_is_a_healthcheck():
    stages, _ = _stages()
    checks = [args for kw, args in stages["production"] if kw == "HEALTHCHECK"]
    assert checks and "/health" in checks[-1]


def test_no_secret_is_baked_into_the_image():
    for keyword, rest in _instructions():
        if keyword in ("ENV", "ARG"):
            names = re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\s*=", rest) or [rest.split()[0]]
            for name in names:
                assert not re.search(r"SECRET|PASSWORD|TOKEN|API_KEY", name, re.I), name


def test_the_runtime_stage_takes_debian_security_updates():
    """A digest-pinned base would otherwise freeze its packages at the day the
    digest was cut."""
    stages, _ = _stages()
    runs = [args for kw, args in stages["production"] if kw == "RUN"]
    assert any("apt-get upgrade -y" in args for args in runs)


def test_dependabot_watches_the_published_dockerfile():
    """Dependabot watched only the two legacy Dockerfiles, never the root one
    that is built and published, which is how the base fell two years behind.
    """
    text = (REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    docker_dirs = re.findall(
        r'package-ecosystem:\s*"docker"\s*\n\s*directory:\s*"([^"]+)"', text
    )
    assert "/" in docker_dirs, docker_dirs
