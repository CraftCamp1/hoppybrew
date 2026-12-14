#!/usr/bin/env python3
"""Every CI job picks its runner the fork-safe way.

The workflows run on GitHub-hosted ``ubuntu-latest`` unless a repository
variable names other runners:

  - ``HB_RUNNER``: a JSON label list for every job, for example
    ``["self-hosted","hoppybrew"]``;
  - ``HB_RUNNER_PINNED``: a JSON label list for the jobs that need more than
    the basics (``actions/setup-python``'s CPython wants an x86-64-v2 CPU, and
    the image builds want a Docker daemon that keeps its layer cache). Falls
    back to ``HB_RUNNER``.

A pull request from a fork always runs on ``ubuntu-latest``, whatever the
variables say: code from outside the repository never runs on a runner the
repository owner hosts.

This check keeps it that way. It reads ``.github/workflows/*.yml`` as text
(no YAML library needed) and fails when:

  - a job's ``runs-on`` is anything but one of the two expressions below;
  - a job has no ``runs-on`` at all (or the file is laid out differently
    from what this reader understands, which would hide one);
  - a workflow is triggered by ``pull_request_target`` or ``workflow_run``,
    the two events that run with the base repository's secrets and write
    token on behalf of a fork;
  - a workflow has no top-level ``permissions:`` block.

A job that needs a different runner is a reason to change this file too, in
the same pull request, where a reviewer sees it.

Usage:
  python scripts/ci/check_workflow_runners.py [WORKFLOW_DIR]
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DIR = ROOT / ".github" / "workflows"

# True for a pull request whose head is not this repository (a fork), and for
# one whose head repository is gone. False for every other event: there is no
# pull_request in the payload then.
FORK_PR = (
    "(github.event.pull_request && "
    "github.event.pull_request.head.repo.full_name != github.repository)"
)

RUNS_ON_ANY = (
    "${{ " + FORK_PR + " && 'ubuntu-latest' || "
    "fromJSON(vars.HB_RUNNER || '\"ubuntu-latest\"') }}"
)
RUNS_ON_PINNED = (
    "${{ " + FORK_PR + " && 'ubuntu-latest' || "
    "fromJSON(vars.HB_RUNNER_PINNED || vars.HB_RUNNER || '\"ubuntu-latest\"') }}"
)
ALLOWED = (RUNS_ON_ANY, RUNS_ON_PINNED)

FORBIDDEN_EVENTS = ("pull_request_target", "workflow_run")

JOB_RE = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
RUNS_ON_RE = re.compile(r"^    runs-on:\s*(.*?)\s*$")
TOP_KEY_RE = re.compile(r"^([A-Za-z_-]+):")


def _strip_comment(line):
    """The line without a trailing ``# comment`` (good enough for these files:
    no value in them contains `` #``)."""
    if line.lstrip().startswith("#"):
        return ""
    return line.split(" #", 1)[0].rstrip()


def check_text(name, text):
    """Problems in one workflow file, as human-readable strings."""
    problems = []
    lines = [_strip_comment(raw) for raw in text.splitlines()]

    top_keys = {m.group(1) for m in map(TOP_KEY_RE.match, lines) if m}
    if "permissions" not in top_keys:
        problems.append(f"{name}: no top-level `permissions:` block (start from `contents: read`)")

    # Triggers: anywhere before `jobs:`, in any of the `on:` forms.
    head = []
    for line in lines:
        if line.startswith("jobs:"):
            break
        head.append(line)
    for event in FORBIDDEN_EVENTS:
        if re.search(rf"\b{event}\b", "\n".join(head)):
            problems.append(f"{name}: triggered by `{event}`, which runs fork code with this repository's secrets")

    if "jobs" not in top_keys:
        problems.append(f"{name}: no `jobs:` found")
        return problems

    in_jobs = False
    jobs = {}
    current = None
    for line in lines:
        if not line:
            continue
        if TOP_KEY_RE.match(line):
            in_jobs = line.startswith("jobs:")
            current = None
            continue
        if not in_jobs:
            continue
        job = JOB_RE.match(line)
        if job:
            current = job.group(1)
            jobs[current] = None
            continue
        runs_on = RUNS_ON_RE.match(line)
        if runs_on and current:
            jobs[current] = runs_on.group(1)

    if not jobs:
        problems.append(f"{name}: no jobs found under `jobs:` (expected two-space indented job ids)")
    for job, runs_on in jobs.items():
        if runs_on is None:
            problems.append(f"{name}: job `{job}` has no `runs-on:` this check can see")
        elif runs_on not in ALLOWED:
            problems.append(
                f"{name}: job `{job}` has `runs-on: {runs_on}`; use one of the two "
                "fork-safe expressions in scripts/ci/check_workflow_runners.py"
            )
    return problems


def check_dir(directory):
    files = sorted(Path(directory).glob("*.yml")) + sorted(Path(directory).glob("*.yaml"))
    problems = []
    for path in files:
        problems.extend(check_text(path.name, path.read_text(encoding="utf-8")))
    return files, problems


def main(argv):
    directory = Path(argv[1]) if len(argv) > 1 else DEFAULT_DIR
    files, problems = check_dir(directory)
    if not files:
        print(f"No workflow files in {directory}")
        return 1
    for problem in problems:
        print(f"ERROR: {problem}")
    if problems:
        return 1
    print(f"{len(files)} workflows: every job picks its runner the fork-safe way.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
