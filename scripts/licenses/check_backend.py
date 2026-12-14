#!/usr/bin/env python3
"""License gate and SBOM for the backend's installed dependencies (#359).

Run inside the environment ``services/backend/requirements.txt`` was installed
into (CI uses a fresh virtualenv). Reads every installed distribution's
metadata -- ``License-Expression`` when present, else the ``License ::``
classifiers, else the ``License`` field -- checks it against
``scripts/licenses/policy.json`` and writes a CycloneDX 1.5 SBOM.

Exit 1 when a distribution is neither allowed nor a named exception
(``"backend": true`` in the policy), or when such an exception matches nothing.

Usage: python scripts/licenses/check_backend.py [sbom-out.json]
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from importlib import metadata

# The tools that run this check are not shipped with the app.
TOOLING = {"pip", "setuptools", "wheel"}

# Classifier / free-text spellings -> SPDX. Only what installed packages say.
CLASSIFIER_SPDX = {
    "MIT License": "MIT",
    "MIT No Attribution License (MIT-0)": "MIT-0",
    "BSD License": "BSD-3-Clause",
    "Apache Software License": "Apache-2.0",
    "ISC License (ISCL)": "ISC",
    "Python Software Foundation License": "PSF-2.0",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "The Unlicense (Unlicense)": "Unlicense",
    "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "GNU Library or Lesser General Public License (LGPL)": "LGPL-2.1-or-later",
}
TEXT_SPDX = {
    "mit": "MIT", "mit license": "MIT", "expat license": "MIT",
    "bsd": "BSD-3-Clause", "bsd license": "BSD-3-Clause", "new bsd license": "BSD-3-Clause",
    "apache 2.0": "Apache-2.0", "apache license 2.0": "Apache-2.0", "apache-2.0": "Apache-2.0",
    "isc": "ISC", "psf": "PSF-2.0", "psf-2.0": "PSF-2.0",
}


def allowed(expression: str, ok: set) -> bool:
    text = expression.strip()
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    if re.search(r"\s+OR\s+", text, re.I):
        return any(allowed(p, ok) for p in re.split(r"\s+OR\s+", text, flags=re.I))
    if re.search(r"\s+AND\s+", text, re.I):
        return all(allowed(p, ok) for p in re.split(r"\s+AND\s+", text, flags=re.I))
    return text.rstrip("+") in ok


def license_of(dist: metadata.Distribution) -> str:
    meta = dist.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression.strip()
    found = []
    for classifier in meta.get_all("Classifier") or []:
        if classifier.startswith("License ::"):
            name = classifier.split("::")[-1].strip()
            found.append(CLASSIFIER_SPDX.get(name, name))
    if found:
        # Several classifiers mean "under any of these", as pip-licenses reads them.
        return " OR ".join(dict.fromkeys(found))
    text = (meta.get("License") or "").strip()
    if text and "\n" not in text and len(text) < 80:
        return TEXT_SPDX.get(text.lower(), text)
    return "UNKNOWN"


def main() -> int:
    repo = os.getcwd()
    policy_file = os.environ.get("LICENSE_POLICY") or os.path.join(repo, "scripts/licenses/policy.json")
    with open(policy_file, encoding="utf-8") as handle:
        policy = json.load(handle)
    ok = set(policy["allowed"])
    exceptions = {k: v for k, v in policy["exceptions"].items() if v.get("backend")}

    packages = {}
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").strip()
        if not name or name.lower() in TOOLING:
            continue
        packages[name.lower()] = (name, dist.version, license_of(dist))
    rows = sorted(packages.values(), key=lambda r: r[0].lower())

    refused, excepted = [], set()
    for name, version, lic in rows:
        if allowed(lic, ok):
            continue
        if name.lower() in exceptions:
            excepted.add(name.lower())
            continue
        refused.append((name, version, lic))
    stale = [n for n in exceptions if n not in excepted]

    tally = {}
    for _, _, lic in rows:
        tally[lic] = tally.get(lic, 0) + 1
    print(f"{len(rows)} installed backend distributions")
    for lic, count in sorted(tally.items(), key=lambda kv: -kv[1]):
        print(f"  {count:4d}  {lic}")

    if len(sys.argv) > 1:
        sbom = {
            "bomFormat": "CycloneDX",
            "specVersion": "1.5",
            "version": 1,
            "metadata": {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "component": {"type": "application", "name": "hoppybrew-backend"},
            },
            "components": [
                {
                    "type": "library",
                    "name": name,
                    "version": version,
                    "purl": f"pkg:pypi/{name.lower()}@{version}",
                    "licenses": (
                        [{"license": {"id": lic}}]
                        if re.fullmatch(r"[A-Za-z0-9.+-]+", lic)
                        else [{"expression": lic}]
                    ),
                }
                for name, version, lic in rows
            ],
        }
        with open(sys.argv[1], "w", encoding="utf-8") as handle:
            json.dump(sbom, handle, indent=2)
            handle.write("\n")
        print(f"SBOM: {sys.argv[1]} ({len(rows)} components)")

    failed = False
    if refused:
        failed = True
        print("\nNot allowed by scripts/licenses/policy.json:", file=sys.stderr)
        for name, version, lic in refused:
            print(f"  {name}=={version}  {lic}", file=sys.stderr)
    if stale:
        failed = True
        print(f"\nBackend exception(s) that match nothing any more: {', '.join(stale)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
