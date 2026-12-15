# Third-party license audit

> Tracking issues: #359 (license audit, SBOM, CI gate), #358 (NOTICE), #103
> (pre-release legal review). The attribution file for users is
> [`NOTICE`](../../NOTICE) at the repository root; this page is the working
> record behind it.

HoppyBrew itself is AGPL-3.0-or-later (`LICENSE.txt`; relicensed from MIT on
13 Dec 2026, before any public release). Permissive and weak-copyleft
dependencies used unmodified are compatible with it; a proprietary one is not.

## How the audit runs

- **Policy**: [`scripts/licenses/policy.json`](../../scripts/licenses/policy.json)
  lists the licenses a shipped dependency may carry, plus named exceptions with
  a reason and the issue that decides them.
- **Gate**: [`.github/workflows/license-check.yml`](../../.github/workflows/license-check.yml)
  runs `scripts/licenses/check_frontend.mjs` (the frontend's production
  dependency tree) and `scripts/licenses/check_backend.py` (everything
  `services/backend/requirements.txt` installs) whenever a dependency or the
  policy changes. A license outside the policy fails the check, and so does an
  exception that no longer matches anything.
- **SBOMs**: both scripts write a CycloneDX 1.5 SBOM. The release workflow
  (`release.yml`, job "Software Bill of Materials") runs them again for the
  tagged commit, adds a syft SBOM of the released image (operating-system
  packages included) and attaches all three to the GitHub Release. A release
  whose dependencies break the policy is not published.

To run the check locally:

```bash
# frontend: from the repository root
(cd services/nuxt3-shadcn && yarn install --frozen-lockfile --production --ignore-scripts)
node scripts/licenses/check_frontend.mjs /tmp/sbom-frontend.cdx.json

# backend: in a fresh virtualenv
python -m venv /tmp/venv && /tmp/venv/bin/pip install -r services/backend/requirements.txt
/tmp/venv/bin/python scripts/licenses/check_backend.py /tmp/sbom-backend.cdx.json
```

## Result on 13 December 2026 (VERSION 1.1.1)

Both checks pass.

| Side | Packages | Licenses |
|---|---|---|
| Frontend, production tree | 529 | MIT 463, ISC 19, Apache-2.0 18, BlueOak-1.0.0 10, BSD-3-Clause 7, BSD-2-Clause 4, 0BSD 2, one each of MPL-2.0, CC-BY-4.0, CC0-1.0, MIT OR Apache-2.0, MIT OR CC0-1.0, BSD-3-Clause OR GPL-2.0 |
| Backend, installed requirements | 61 | MIT 31, BSD-3-Clause 12, Apache-2.0 5, PSF-2.0 2, BSD-2-Clause 2, one each of MPL-2.0 (certifi), LGPL-3.0-only (psycopg), MIT-CMU (Pillow), MIT-0, ISC, Unlicense, MIT AND PSF-2.0, Apache-2.0 OR BSD-3-Clause, Apache-2.0 OR BSD-2-Clause |
| Image (syft, sha-d278e3f) | 124 Debian packages, 62 Python packages | Debian base packages under their own licenses (several GPL/LGPL), unmodified |

Weak copyleft is allowed for libraries used unmodified (certifi MPL-2.0,
psycopg LGPL-3.0). MIT-CMU (Pillow) is a permissive MIT-style licence and is
on the allowed list.
The earlier note that the `config` package had a custom "All Rights Reserved"
license no longer holds: version 0.5.1 declares the BSD license in its
metadata.

The policy has no exceptions. Highcharts (proprietary) drew the fermentation
chart and the fermentation profile's temperature chart until it was replaced
with Apache ECharts (Apache-2.0, with ZRender BSD-3-Clause and tslib 0BSD);
its NOTICE text is carried in [`NOTICE`](../../NOTICE).

## Open decisions

1. **Debian packages in the image.** The image carries unmodified GPL/LGPL
   operating-system packages from the official Python base image. NOTICE
   points to Debian for the corresponding source; whether that is enough for
   distributing the image is a question for whoever signs off #103.

## Known gap in the gate

The frontend check walks `dependencies` only. A few `devDependencies` also end
up in the served web app: the icon sets `@iconify-json/lucide` (ISC) and
`@iconify-json/mdi` (Apache-2.0), `@nuxt/icon` and the PWA service worker from
`@vite-pwa/nuxt` (workbox, MIT). All are permissive and named in NOTICE, but a
future license change there would not be caught. Checking them means a full
`yarn install` in the license job instead of `--production`.
