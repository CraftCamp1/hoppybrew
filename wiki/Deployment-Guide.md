# Deployment Guide

How to run HoppyBrew on your own server. The [README](../README.md#quick-start)
is the source of truth for installing; this page collects the same steps with
links to the longer guides.

## What runs

HoppyBrew is two containers:

- **app**: the image `ghcr.io/hoppybrew/hoppybrew`. FastAPI serves the API
  under `/api` and the built web app on the same port (8000 inside the
  container).
- **db**: PostgreSQL 16.

`docker-compose.example.yml` pulls the published image and is the file to run.
`docker-compose.yml` builds the image from source and is for working on the
code (see the [Development Guide](Development-Guide.md)).

## Install

You need Docker with Docker Compose.

```bash
mkdir hoppybrew && cd hoppybrew
curl -fsSLO https://raw.githubusercontent.com/hoppybrew/hoppybrew/main/docker-compose.example.yml
curl -fsSL -o .env https://raw.githubusercontent.com/hoppybrew/hoppybrew/main/.env.example
```

Open `.env` and set the two required values, `SECRET_KEY` (at least 32
characters) and `DATABASE_PASSWORD`. `openssl rand -hex 32` prints a suitable
random string.

```bash
docker compose -f docker-compose.example.yml up -d
```

The database migrations run when the app starts; there is nothing else to run.

## First sign-in

On the first start HoppyBrew creates an `admin` account with a random password
and prints it **once** in the container log:

```bash
docker compose -f docker-compose.example.yml logs app
```

Look for the box that starts with "HoppyBrew first run", sign in at
<http://localhost:3010/> and change the password under **My Account**. To choose
the password yourself, set `HOPPYBREW_ADMIN_PASSWORD` (at least 8 characters)
in `.env` before the first start.

Lost the admin password? Set `HOPPYBREW_ADMIN_RESET=true` together with a new
`HOPPYBREW_ADMIN_PASSWORD`, restart once, then set `HOPPYBREW_ADMIN_RESET` back
to `false`.

## Demo data

To look around first, set `HOPPYBREW_DEMO_DATA=true` in `.env` before the first
start. On an empty database HoppyBrew then adds a made-up brewery, once, with
the users `demo-brewer` and `demo-viewer` (passwords printed once in the log).
All demo names start with `[Demo]`. To remove the demo and keep your own data:

```bash
docker compose -f docker-compose.example.yml exec app python -m seeds demo --remove
```

## Reaching it from other devices

The compose file publishes the port on `127.0.0.1` only, so
<http://localhost:3010/> works only in a browser on the server itself. Either:

- put a reverse proxy with HTTPS in front of it, as
  [Running HoppyBrew behind a reverse proxy](../docs/deployment/reverse-proxy.md)
  explains (Caddy, nginx, Cloudflare Tunnel); or
- change the `ports:` line in `docker-compose.example.yml` to
  `"${HOPPYBREW_PORT:-3010}:8000"` and open `http://<server address>:3010/`.

HoppyBrew's own sign-in protects every page and every API route either way.

## Settings

Every setting is in [`.env.example`](../.env.example) with a description and its
default. The ones most people need:

| Setting | What it does |
|---|---|
| `SECRET_KEY` | Required. Signs sign-ins. At least 32 characters. |
| `DATABASE_PASSWORD` | Required. Password of the PostgreSQL user. |
| `HOPPYBREW_TAG` | The release to run. Unset means the version the compose file came with. |
| `HOPPYBREW_PORT` | Port on the host, default `3010`. |
| `HOPPYBREW_ADMIN_PASSWORD` | The first admin's password instead of a random one. Only used on the very first start. |
| `HOPPYBREW_DEMO_DATA` | `true` adds the demo brewery to an empty database, once. |
| `API_DOCS` | Who may open `/docs`: `signed-in` (default), `public` or `off`. |
| `HOPPYBREW_HOME_ASSISTANT` | `true` turns on the read-only Home Assistant endpoints. |
| `LOG_LEVEL` | `INFO` by default; `DEBUG` when you are chasing a problem. |

## Backups

Two volumes hold your data: `postgres_data` (the database) and `uploads`
(pictures and attachments). Back up both. A database dump:

```bash
docker compose -f docker-compose.example.yml exec -T db \
  pg_dump -U postgres hoppybrew_db | gzip > hoppybrew-$(date +%Y%m%d-%H%M).sql.gz
```

## Upgrading

The compose file pins a release, so nothing changes until you set a new
`HOPPYBREW_TAG` and run `docker compose -f docker-compose.example.yml up -d`.
Database changes are applied when the app starts.
[Upgrade and roll back](../documents/guides/UPGRADE_AND_ROLLBACK.md) explains
how to back up first, upgrade, check the result and go back if needed. The
[changelog](../CHANGELOG.md) says what each release changes.

## Home Assistant

The Home Assistant endpoints are off by default. Set
`HOPPYBREW_HOME_ASSISTANT=true`, restart, and give Home Assistant a token from
an account (a `viewer` is enough). See
[HOMEASSISTANT_INTEGRATION.md](../documents/features/HOMEASSISTANT_INTEGRATION.md)
and [`homeassistant_config_example.yaml`](../homeassistant_config_example.yaml).

## Health

`GET /health` needs no sign-in and answers with the status, the version and the
git revision. The container's own health check uses it.

```bash
curl -fsS http://localhost:3010/health
```
