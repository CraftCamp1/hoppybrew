#!/usr/bin/env python3
"""Fail on a backend dependency with a known, fixable vulnerability.

Reads the JSON report of ``pip-audit -r services/backend/requirements.txt
--format json`` (see .github/workflows/dependency-audit.yml) and exits 1 when any
advisory has a fixed version to move to. An advisory with no fix yet is
printed as a warning and does not fail: there is nothing a PR could change.

pip-audit itself exits 1 on any advisory, fixable or not, so the workflow
ignores its exit code and lets this decide. A missing or unreadable report
(pip-audit could not resolve the requirements, say) fails here too.

Usage: python scripts/security/pip_audit_gate.py pip-audit.json
"""

from __future__ import annotations

import json
import sys


def main(path: str) -> int:
    try:
        with open(path, encoding="utf-8") as handle:
            report = json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"::error::No usable pip-audit report at {path}: {exc}")
        return 1

    fixable, unfixed = [], []
    for dep in report.get("dependencies", []):
        if dep.get("skip_reason"):
            print(f"::warning::pip-audit skipped {dep.get('name')}: {dep['skip_reason']}")
            continue
        for vuln in dep.get("vulns", []):
            row = (dep["name"], dep["version"], vuln["id"], ", ".join(vuln.get("fix_versions") or []))
            rows = fixable if vuln.get("fix_versions") else unfixed
            # pip-audit can report one package twice (reached by two paths).
            if row not in rows:
                rows.append(row)

    for name, version, vuln_id, _ in unfixed:
        print(f"::warning::{name} {version}: {vuln_id} has no fixed release yet")
    for name, version, vuln_id, fixes in fixable:
        print(f"::error::{name} {version}: {vuln_id}, fixed in {fixes}")

    if fixable:
        print(f"{len(fixable)} known vulnerabilities with a fix available. Upgrade the pins in "
              "services/backend/requirements.txt to the smallest fixed version that keeps the tests green.")
        return 1
    print(f"No fixable vulnerabilities ({len(unfixed)} without a fix yet).")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
