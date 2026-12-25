# Upgrade and roll back

How to move a HoppyBrew install that runs from the published image,
`ghcr.io/hoppybrew/hoppybrew` (`docker-compose.example.yml` in the repository
root), to a newer release, and how to go back if the new one misbehaves.

The example compose file pins the image to a release through `HOPPYBREW_TAG`
in `.env`, never `latest`, so nothing changes until you change that value.
Database migrations run by themselves when the app container starts.

## Before you upgrade

1. Read the release notes (GitHub Releases, or `CHANGELOG.md`) for the version
   you are moving to. A release that changes the database schema says so.
2. Note the version you run now: `HOPPYBREW_TAG` in `.env`, or ask the app:

   ```bash
   curl -s localhost:3010/health
   # {"status": "ok", "detail": "...", "version": "2.17.0", "revision": "655502a4c1d2"}
   ```

   `version` is the release, `revision` the first 12 characters of the commit
   the image was built from.
3. Back up the database. This dump is your way back if the new release
   migrates the schema and you then need to return to the old one:

   ```bash
   docker compose -f docker-compose.example.yml exec -T db \
     pg_dump -U postgres hoppybrew_db | gzip > hoppybrew-$(date +%Y%m%d-%H%M).sql.gz
   ```

   (Use your own `DATABASE_USER` / `DATABASE_NAME` if you changed them.)
   Uploaded pictures and attachments live in the `uploads` volume; an upgrade
   does not touch them, but include the volume in your regular backups.

## Upgrade

1. Set the new version in `.env`:

   ```bash
   HOPPYBREW_TAG=2.17.0
   ```

2. Pull and restart:

   ```bash
   docker compose -f docker-compose.example.yml pull app
   docker compose -f docker-compose.example.yml up -d
   ```

3. Check that the new build is the one answering, not just that something is
   healthy:

   ```bash
   curl -s localhost:3010/health
   ```

   `status` must be `ok` and `version` the release you set. If the app does
   not come up, `docker compose -f docker-compose.example.yml logs app` shows
   why; a migration that fails stops startup on purpose, with the reason in
   the log.

## Roll back

1. Set `HOPPYBREW_TAG` back to the version you ran before and restart:

   ```bash
   docker compose -f docker-compose.example.yml up -d
   ```

2. Check `/health` again: `version` must be the old release.
3. **If the newer release migrated the database**, the old code may not
   understand the new schema (the app refuses to start, or pages fail).
   Restore the dump you took before upgrading, with the app stopped:

   ```bash
   docker compose -f docker-compose.example.yml stop app
   docker compose -f docker-compose.example.yml exec -T db \
     psql -U postgres -c 'DROP DATABASE hoppybrew_db' -c 'CREATE DATABASE hoppybrew_db'
   gunzip -c hoppybrew-<timestamp>.sql.gz | \
     docker compose -f docker-compose.example.yml exec -T db psql -U postgres -d hoppybrew_db
   docker compose -f docker-compose.example.yml start app
   ```

   Anything recorded after the dump (new readings from a device, brew-day
   notes) is lost by this. If a fermentation is running, export its readings
   first (`GET /api/batches/{id}/fermentation/readings`).

## Pinning an exact build

Besides the release tags (`2.1.0`, `2.1`, `2`), every commit on `main` is
published as `sha-<first 7 characters>`, for example `sha-655502a`. Setting
`HOPPYBREW_TAG` to one of those runs exactly that build; it is meant for
testing a fix before it is released, not for everyday use.
