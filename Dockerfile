# =============================================================================
# HoppyBrew - one app image: FastAPI serves the API and the built SPA (#377)
# =============================================================================
# Build context is the REPO ROOT (both services are needed):
#
#   docker build -t hoppybrew \
#     --build-arg GIT_SHA="$(git rev-parse HEAD)" \
#     --build-arg BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)" .
#   docker run --rm -p 8000:8000 --env-file .env hoppybrew
#
# GIT_SHA and BUILD_DATE are optional. Without them the image still works, but
# /health reports the revision as "unknown" and the version badge shows no
# build. The published images get both from .github/workflows/docker-publish.yml.
#
# The image answers /api/** and /health exactly as the backend always has, and
# serves the generated Nuxt SPA on the same port, so there is one origin and no
# reverse-proxy special case for /api. See services/backend/asgi.py.
#
# Layout is deliberately identical to the old backend image - same `app` user,
# same WORKDIR /home/app, same /home/app/uploads - so an existing uploads bind
# mount carries over untouched.
#
# Base images are pinned by digest (release phase 4): a rebuild gets exactly
# the image that was reviewed, and a base update is a Dependabot PR that
# changes the digest, not a surprise on the next build. The tag stays in front
# of the digest so a reader can see which release it is.
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: SPA - `nuxt generate` the static single-page app
# -----------------------------------------------------------------------------
FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS spa

WORKDIR /spa

# Dependencies first, so a source-only change does not reinstall them.
COPY services/nuxt3-shadcn/package.json services/nuxt3-shadcn/yarn.lock ./
RUN corepack enable && yarn install --frozen-lockfile

COPY services/nuxt3-shadcn/ ./

# Build identity, surfaced in the UI version badge; changes every deploy.
ARG GIT_SHA=""
ARG BUILD_DATE=""
ENV NUXT_PUBLIC_GIT_SHA=$GIT_SHA
ENV NUXT_PUBLIC_BUILD_DATE=$BUILD_DATE

# No API URL build arg: the browser calls the relative /api on its own origin
# (nuxt.config.ts defaults API_BASE_URL to /api). A static SPA bakes its runtime
# config in at build time, which is exactly why the base has to be relative.
RUN yarn run generate

# -----------------------------------------------------------------------------
# Stage 2: Wheels - build Python dependencies with a toolchain present
# -----------------------------------------------------------------------------
# Debian 13 (trixie). The 3.12.8 base was Debian 12.9 from December 2024:
# Trivy counted 6 CRITICAL and 138 HIGH OS findings in the published image on
# 13 Dec 2026, plus setuptools 70.3.0 (CVE-2025-47273), which this base no
# longer ships. Both Python stages use the same base so the wheels built here
# load in the runtime stage.
FROM python:3.12.16-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS builder

WORKDIR /build

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# The base image bundles pip 24.3.1, which pip-audit flags (PYSEC-2026-1795,
# -1796, -2875, -2876, -196, -3721); 26.2 is the first release that clears
# all of them. Even the newest python:3.12-slim still ships pip 25.0.1, so a
# base-image bump alone would not fix this.
RUN pip install --no-cache-dir --upgrade 'pip>=26.2'

COPY services/backend/requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# -----------------------------------------------------------------------------
# Stage 3: Production - runtime only, no build tools, no Node
# -----------------------------------------------------------------------------
FROM python:3.12.16-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS production

# `apt-get upgrade` takes the Debian security fixes published after the base
# digest was cut (glibc, OpenSSL and zstd had fixed packages on 13 Dec 2026
# that the base did not have yet), so a pinned base does not mean frozen
# packages.
RUN apt-get update && \
    apt-get upgrade -y --no-install-recommends && \
    apt-get install -y --no-install-recommends \
    postgresql-client \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# The same pip upgrade as the builder stage, as root and before `USER app`:
# the pip that stays in the shipped image is this stage's system pip.
RUN pip install --no-cache-dir --upgrade 'pip>=26.2'

# Non-root user (same name and home as the previous backend image).
# uid/gid 1000 written out, not left to useradd: the live uploads bind mount
# and every existing named volume are owned by 1000, and a base image that
# already had a uid-1000 user would otherwise move `app` to 1001 and lock it
# out of its own files.
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash app

USER app

WORKDIR /home/app

# The uploads directory exists in the image, owned by app. Docker gives a new,
# empty named volume the owner of the directory it is mounted on; without this
# the `uploads` volume of the compose files came up owned by root and every
# upload failed with "Permission denied". A bind mount keeps its host owner:
# make that directory 1000:1000 (docs/deployment/reverse-proxy.md).
# /home/app/plugins is the mount point for an optional plugin folder
# (HOPPYBREW_PLUGINS_DIR, examples/plugins/README.md); the app only reads it.
RUN mkdir -p /home/app/uploads /home/app/plugins

# Bind-mounted rather than COPYed: a COPY would leave the 73 MB of wheels in a
# layer of the final image, where nothing ever reads them again.
RUN --mount=type=bind,from=builder,source=/wheels,target=/wheels \
    pip install --user --no-cache-dir /wheels/*

ENV PATH="/home/app/.local/bin:${PATH}"

# Application code.
COPY --chown=app:app services/backend/ .

# The generated SPA, where asgi.spa_directory() looks for it.
COPY --from=spa --chown=app:app /spa/.output/public ./static

# Build identity for the backend: /health and /version report it
# (app_version.get_git_sha reads GIT_SHA), so a deploy can be checked against
# the commit it meant to ship. Declared last, because it changes on every
# commit and would otherwise invalidate the cached layers above.
ARG GIT_SHA=""
ARG BUILD_DATE=""
ENV GIT_SHA=$GIT_SHA \
    BUILD_DATE=$BUILD_DATE

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=40s \
    CMD curl -f http://localhost:8000/health || exit 1

# asgi:app = the FastAPI app plus the SPA (main:app is the API alone).
CMD ["/home/app/.local/bin/uvicorn", "asgi:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "5"]
