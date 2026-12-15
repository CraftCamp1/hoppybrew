# Troubleshooting

Common problems and their fixes. The commands assume the
[README quick start](../README.md#quick-start) setup: you are in the folder with
`docker-compose.example.yml` and `.env`. With the source checkout's
`docker-compose.yml`, leave out `-f docker-compose.example.yml`.

## Table of Contents

- [Installing and starting](#installing-and-starting)
- [Signing in](#signing-in)
- [Reaching the app](#reaching-the-app)
- [Database](#database)
- [Integrations](#integrations)
- [Development](#development)
- [Still stuck?](#still-stuck)

---

## Installing and starting

### `docker compose` stops with "DATABASE_PASSWORD must be set"

Set `DATABASE_PASSWORD` in `.env`. Any long random string works:
`openssl rand -hex 32`.

### The app container keeps restarting

Read its output:

```bash
docker compose -f docker-compose.example.yml logs --tail=100 app
```

- **SECRET_KEY is the built-in default, or a placeholder**: set a real
  `SECRET_KEY` (at least 32 characters) in `.env`, then
  `docker compose -f docker-compose.example.yml up -d`.
- **A migration failed**: the app stops rather than run on a half-migrated
  database. Keep the output and open an issue. To get back to a working
  install, see [Upgrade and roll back](../documents/guides/UPGRADE_AND_ROLLBACK.md).

### "port is already allocated"

Another program uses port 3010. Set `HOPPYBREW_PORT` in `.env` to a free port
and start again.

### The image does not download

Check the tag. `HOPPYBREW_TAG` must name a published release, such as `2.1.0`,
without a leading `v`. The releases are listed on the
[releases page](https://github.com/hoppybrew/hoppybrew/releases).

---

## Signing in

### I cannot find the admin password

It is printed **once**, on the first start, in a box that starts with
"HoppyBrew first run":

```bash
docker compose -f docker-compose.example.yml logs app
```

If the log has been rotated away, reset it: set `HOPPYBREW_ADMIN_RESET=true`
and a new `HOPPYBREW_ADMIN_PASSWORD` (at least 8 characters) in `.env`, start
again with `docker compose -f docker-compose.example.yml up -d`, sign in, and
set `HOPPYBREW_ADMIN_RESET` back to `false`.

### "Too many failed sign-in attempts"

Failed sign-ins are counted per client address and per account name. Wait as
long as the message says (at most 15 minutes); there is no permanent lockout.

### `/docs` answers 401

The API docs need a sign-in by default. Sign in to the app first, then open
`/docs` in the same browser. `API_DOCS=public` in `.env` opens them to anybody
who can reach the app; `PRODUCTION=true` turns them off.

### A script gets 401 or 403

Every API route except sign-in, sign-out, the health probes and the device
ingest needs a token. Get one from `POST /api/auth/token` and send it as
`Authorization: Bearer <token>`. A `403` means the account's role may not do
that (a `viewer` cannot change anything). See
[API_DOCUMENTATION.md](../documents/API_DOCUMENTATION.md#authentication).

---

## Reaching the app

### It works on the server but not from my phone or laptop

The compose file publishes the port on `127.0.0.1` only. Put a reverse proxy
with HTTPS in front of it, or change the `ports:` line to
`"${HOPPYBREW_PORT:-3010}:8000"`. The
[README](../README.md#quick-start) and
[Running HoppyBrew behind a reverse proxy](../docs/deployment/reverse-proxy.md)
explain both.

### Behind a reverse proxy, sign-in does not stick

The session cookie is marked `Secure` when the sign-in page is HTTPS
(`AUTH_COOKIE_SECURE=auto`, the default), and a browser does not keep a
`Secure` cookie for a plain-HTTP page. If you set `AUTH_COOKIE_SECURE=true`,
open the app over HTTPS only. See
[Running HoppyBrew behind a reverse proxy](../docs/deployment/reverse-proxy.md).

---

## Database

### Where is my data?

In the `postgres_data` volume (the database) and the `uploads` volume
(pictures and attachments). `docker compose down` keeps them;
`docker compose down -v` **deletes them**.

### Back up and restore

See the [Operations Runbook](Operations-Runbook.md#backups) and
[Upgrade and roll back](../documents/guides/UPGRADE_AND_ROLLBACK.md).

### Open a database shell

```bash
docker compose -f docker-compose.example.yml exec db psql -U postgres hoppybrew_db
```

The database publishes no port on the host, on purpose.

---

## Integrations

### iSpindel readings do not appear

- The Server URL on the device must be HoppyBrew's address **on your local
  network**, for example `http://192.168.1.10:3010/api/ingest/ispindel`, and
  the device must be able to reach that port. A public address behind an
  access proxy will not work: a device cannot sign in to it.
- The token must be the one HoppyBrew showed when you added the device. Lost
  it? Press **New token** under **Settings > External Devices** and enter the
  new one on the device.
- The device must be assigned to a batch.

See [DEVICE_INGEST.md](../documents/features/DEVICE_INGEST.md).

### Home Assistant sensors are unavailable

- `HOPPYBREW_HOME_ASSISTANT=true` must be set; without it the endpoints answer
  404.
- The sensor needs an `Authorization: Bearer <token>` header, and the token
  expires after `ACCESS_TOKEN_EXPIRE_MINUTES` (7 days by default).
- Test from the Home Assistant host:
  `curl -H "Authorization: Bearer $TOKEN" http://<hoppybrew>:3010/api/homeassistant/summary`.

See [HOMEASSISTANT_INTEGRATION.md](../documents/features/HOMEASSISTANT_INTEGRATION.md).

### "Load styles" fails

Loading beer styles downloads them, so the server needs an internet
connection.

---

## Development

For working on the code, see the Troubleshooting section of
[DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md#troubleshooting). Two common
ones:

- **`yarn install` or `yarn dev` fails**: check `node --version` (20 or later),
  then remove `node_modules` and `.nuxt` and run `yarn install` again.
- **The dev server cannot reach the API**: `yarn dev` forwards `/api` to
  `http://localhost:8000`. Start the API with
  `uvicorn main:app --reload --port 8000` in `services/backend`, or set
  `NUXT_PUBLIC_API_URL` to where it runs.

---

## Still stuck?

1. Search the [open and closed issues](https://github.com/hoppybrew/hoppybrew/issues?q=is%3Aissue).
2. Ask in [GitHub Discussions](https://github.com/hoppybrew/hoppybrew/discussions),
   or [open an issue](https://github.com/hoppybrew/hoppybrew/issues/new/choose).
3. Include the version (from `/health`), how you installed it, what you did,
   what you expected and what happened, and the relevant app output. Leave out
   passwords and tokens.

See [SUPPORT.md](../SUPPORT.md).
