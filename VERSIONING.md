# Versioning Strategy

HoppyBrew follows [Semantic Versioning 2.0.0](https://semver.org/).

## Version Format: `MAJOR.MINOR.PATCH`

- **MAJOR**: Breaking changes that require migration or significant user action
- **MINOR**: New features, backwards-compatible functionality additions
- **PATCH**: Bug fixes, security patches, backwards-compatible changes

## Current Version

The current version is stored in the `VERSION` file at the repository root.

## Version History

| Version | Date       | Type  | Summary |
|---------|------------|-------|---------|
| 1.0.0   | -          | Major | Initial stable release |
| 1.1.0   | 2024-12-17 | Minor | Ledger-based inventory system (stock management, shopping list) |
| 1.1.1   | 2025-12-18 | Patch | CI semver image tags; DockerHub-first publish; frontend fixes |
| 2.0.0   | 2026-12-14 | Major | First public release (a 1.1.x database is not upgraded in place): AGPL-3.0 licence, one app image, guided Brew Day, water chemistry, several users, add-ons |
| 2.1.0   | 2026-12-15 | Minor | New installs: recipe ingredient editing, estimated OG/FG/ABV, a starter ingredient library, a getting-started card |
| 2.1.1   | 2026-12-15 | Patch | Polish from fresh-install tests: VAT rate setting, USD/CHF, one date format, clearer recipe and style pages, docs that match the app |
| 2.2.0   | 2026-12-21 | Minor | Keg conditioning: carbonation guide (pressure and temperature), trend and manual readings on the Conditioning page, hydrometers unassigned on packaging |
| 2.2.1   | 2026-12-21 | Patch | Default schedule adds Dry Hop only for a batch with a dry-hop addition |
| 2.3.0   | 2026-12-21 | Minor | Kegging or bottling is the step into Conditioning; the Conditioning page follows kegs or bottles; the Packaging page is gone |
| 2.4.0   | 2026-12-21 | Minor | Conditioning page rebuilt like the Fermentation page, with a carbonation estimate for kegs and bottles; recipes and batches carry a beverage type (groundwork for cider) |
| 2.5.0   | 2026-12-22 | Minor | Cider: recipes with juice, sugars and additives, and batches through a Must phase to the keg or bottle; the recipe style picker offers every style |
| 2.6.0   | 2026-12-22 | Minor | The packaging record can list its kegs one by one; the Conditioning page estimates each keg on its own |
| 2.7.0   | 2026-12-22 | Minor | Cider can be stabilised and back-sweetened after fermentation, with the final ABV that follows; a demo cider |
| 2.8.0   | 2026-12-22 | Minor | The 16 BJCP cider and perry styles, a beer/cider filter on the Styles page; one bad row no longer breaks the shopping list |
| 2.9.0   | 2026-12-22 | Minor | Shared Recipes: browse and copy recipes from a public collection, and share your own |
| 2.9.1   | 2026-12-22 | Patch | The dashboard no longer calls running or finished tasks overdue |
| 2.10.0  | 2026-12-22 | Minor | AI chat with your own provider, Flavour Wheel, style chart and Find by taste |
| 2.11.0  | 2026-12-23 | Minor | Tasting Journal with photos, expected flavours and how they change over time |
| 2.12.0  | 2026-12-24 | Minor | Ratings and Trending for shared recipes, a new logo |
| 2.13.0  | 2026-12-25 | Minor | New colours in light and dark, Mistral for the AI chat |
| 2.14.0  | 2026-12-25 | Minor | Ingredients come out of stock on brew day, livelier colours |
| 2.15.0  | 2026-12-25 | Minor | Make it mine: turn a recipe into one you can buy and brew |
| 2.16.0  | 2026-12-25 | Minor | The AI chat can choose the profiles of a batch |
| 2.17.0  | 2026-12-25 | Minor | HoppyBrew in Slovak and Czech, a yearly record to print, charts back on Planning |

> `2.0.0` collects everything merged since `v1.1.1` (guided Brew Day, water/pH
> chemistry, several users, the single app image, rebuilt migrations, and more);
> see its section in `CHANGELOG.md`, including "Upgrading from 1.1.x". Work
> merged after it is tracked under `[Unreleased]` there.

## How to Release

Two different things happen, and only one of them needs a tag:

- **Shipping.** Every merge to `main` publishes the app image
  (`ghcr.io/hoppybrew/hoppybrew:latest` and `:sha-<7>`) through
  `.github/workflows/docker-publish.yml`, and production follows `latest`. No
  tag is involved; see `documents/guides/UPGRADE_AND_ROLLBACK.md`.
- **Naming a version.** Pushing a `vX.Y.Z` tag gives that commit a version:
  `docker-publish.yml` adds the semver image tags, and
  `.github/workflows/release.yml` cuts the GitHub Release. A tag does not
  deploy anything.

There is no manual `podman build/push`; CI (`docker/build-push-action` +
`docker/metadata-action`) does all image building and tagging.

### Steps

1. Move the `[Unreleased]` entries in `CHANGELOG.md` into a new dated
   `## [X.Y.Z] - YYYY-MM-DD` section, and add a fresh empty `[Unreleased]`.
2. Update the version with `scripts/bump-version.sh` (or edit `VERSION` and run
   `python scripts/check_versions.py --sync`) and add a row to the history
   table above.
3. Commit on a branch and merge to `main` via PR (never commit release bumps
   straight to `main`).
4. Optional rehearsal: run the **Release Automation** workflow from `main` in
   the Actions tab (`dry-run` stays ticked). It does everything in step 6
   except publishing, for the version in `VERSION`.
5. Tag the merge commit and push the tag:
   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```
6. The tag push triggers CI:
   - `docker-publish.yml` runs the full tests and smoke checks (always, on a
     tag) and pushes the image with the semver tags below.
   - `release.yml` checks that `CHANGELOG.md` has a `## [X.Y.Z]` section,
     packages the backend and frontend source archives, generates the release
     notes, waits for the `docker-publish.yml` run of the tag, and creates the
     **GitHub Release** with both archives attached only once that run has
     pushed the `X.Y.Z` image (it asks ghcr.io, or Docker Hub in the private
     repository). It does not run the tests again: the image run already did,
     for the same commit.
     A tag with a pre-release suffix (`vX.Y.Z-rc.1`) is published as a
     pre-release.

If the release run fails after the tag is pushed, fix the cause (if the image
run failed, fix and re-run that first) and run **Release Automation** again
from the tag ("Use workflow from" > Tags) with `dry-run` unticked. The
workflow never creates a tag itself.

### Docker Image Tags (produced by CI)

`docker/metadata-action` derives these tags automatically from the pushed tag —
you do not create them by hand:
- `X.Y.Z` — specific version (from `type=semver,pattern={{version}}`)
- `X.Y`   — minor line (`type=semver,pattern={{major}}.{{minor}}`)
- `X`     — major line (`type=semver,pattern={{major}}`)
- `sha-<7>` — the exact commit (also on every build of `main`)
- `latest` — most recent build of the default branch (not moved by a tag)

There is one image, `ghcr.io/hoppybrew/hoppybrew` (API + SPA, #377). It is
pushed with `GITHUB_TOKEN` when the workflow runs in a repository owned by the
account in the `HB_GHCR_OWNER` repository variable (default `hoppybrew`). The
same build also goes to Docker Hub where the `DOCKERHUB_USERNAME` and
`DOCKERHUB_TOKEN` secrets are set; a fork with neither pushes nothing.

## Version Bumping Guidelines

### When to bump MAJOR (e.g., 1.0.0 → 2.0.0)
- Breaking API changes
- Database schema changes requiring manual migration
- Removing deprecated features
- Major architectural changes

### When to bump MINOR (e.g., 1.0.0 → 1.1.0)
- New features (like the inventory ledger system)
- New API endpoints
- New UI pages or components
- Non-breaking database migrations
- Significant improvements

### When to bump PATCH (e.g., 1.0.0 → 1.0.1)
- Bug fixes
- Security patches
- Performance improvements
- Documentation updates
- Dependency updates (non-breaking)

## Pre-release Versions

For testing and development:
- `X.Y.Z-alpha.N` - Early development, unstable
- `X.Y.Z-beta.N` - Feature complete, testing
- `X.Y.Z-rc.N` - Release candidate, final testing

## Scripts

### Bump Version (future automation)
```bash
# Read current version
VERSION=$(cat VERSION)

# Bump patch: 1.0.0 -> 1.0.1
# Bump minor: 1.0.0 -> 1.1.0  
# Bump major: 1.0.0 -> 2.0.0
```

## CI/CD Integration

`.github/workflows/release.yml` runs on a `v*` tag push, on manual dispatch, and
as a rehearsal on any pull request that changes the workflow file itself. It:
1. Fails if `CHANGELOG.md` has no `## [X.Y.Z]` section matching the version
   being released (the guard against drift, #254).
2. Builds and uploads the release packages (backend and frontend sources).
3. Generates the release notes.
4. Waits for the `docker-publish.yml` run of the tag and requires that its
   "Build and Push App" job succeeded and that the registry it pushed to
   (ghcr.io in the `hoppybrew` organisation, Docker Hub otherwise) has the
   `X.Y.Z` image tag. That run is also the release's test gate: on a tag it
   always runs the backend and frontend suites, the route sweep and the image
   smoke.
   A rehearsal checks the newest successful publish of `main` instead.
5. Creates the GitHub Release with the notes and both packages attached. A
   rehearsal (a pull request, or a dispatch with `dry-run` ticked or from a
   branch) stops before this step.

It does not build, test or push images and does not deploy.

`.github/workflows/docker-publish.yml` runs on pushes to `main`/`develop` and on
`v*` tags. It uses `docker/metadata-action` to derive the image tags and pushes
the app image to ghcr.io and/or Docker Hub (see "Docker Image Tags" above). A
production install that follows the default branch pulls `latest`; see
`documents/guides/UPGRADE_AND_ROLLBACK.md`.
