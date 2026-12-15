# Operations Runbook

For an install that runs from `docker-compose.example.yml`, as in the
[README quick start](../README.md#quick-start). The commands are run in the
folder that holds the compose file and `.env`. With the source checkout's
`docker-compose.yml`, leave out `-f docker-compose.example.yml`.

## Health Checks

| Check | Command | Expected result |
| --- | --- | --- |
| App health | `curl -fsS http://localhost:3010/health` | `"status": "ok"` with the version and git revision. `"degraded"` explains itself in `detail`, for example no admin account. |
| Containers | `docker compose -f docker-compose.example.yml ps` | `app` and `db` running and `healthy` |
| App output | `docker compose -f docker-compose.example.yml logs --tail=100 app` | No `ERROR` lines |
| Home Assistant (if enabled) | `curl -fsS -H "Authorization: Bearer $TOKEN" http://localhost:3010/api/homeassistant/summary` | Batch counts as JSON |

`/health` needs no sign-in. Everything under `/api` does. An admin can also
read the application log in the app, or with
`curl -H "Authorization: Bearer $TOKEN" http://localhost:3010/api/logs`
(answers `{"log_content": "..."}`).

## Routine Tasks

1. **Regularly**: back up the database and the uploads (below).
2. **When a release comes out**: read the [changelog](../CHANGELOG.md), then
   upgrade (below).
3. **Now and then**: refresh the beer styles from the **Beer Styles** page.

## Backups

The data is in two volumes: `postgres_data` (the database) and `uploads`
(pictures and attachments). Back up both.

```bash
# The database
docker compose -f docker-compose.example.yml exec -T db \
  pg_dump -U postgres hoppybrew_db | gzip > hoppybrew-$(date +%Y%m%d-%H%M).sql.gz
```

Keep copies somewhere other than the server, and try a restore now and then.
[Upgrade and roll back](../documents/guides/UPGRADE_AND_ROLLBACK.md) shows how
to restore a dump. If you changed `DATABASE_USER` or `DATABASE_NAME` in `.env`,
use your values.

## Upgrades

1. Back up (above).
2. Set `HOPPYBREW_TAG` in `.env` to the new release.
3. `docker compose -f docker-compose.example.yml up -d`
4. Check `/health`: the `version` is the new one and `status` is `ok`.

Database migrations run when the app starts. A migration that fails stops the
container rather than serving a half-migrated database; the app output says
why. [Upgrade and roll back](../documents/guides/UPGRADE_AND_ROLLBACK.md) has
the full procedure, including going back to the previous release.

## Incident Response

| Symptom | Actions |
| --- | --- |
| `docker compose` refuses to start | A missing `DATABASE_PASSWORD` stops it with a message saying so. Set it in `.env`. |
| The app does not start or keeps restarting | `docker compose -f docker-compose.example.yml logs app`. A `SECRET_KEY` that is unset or still the example value, or a failed migration, is named there. |
| `/health` says `degraded`: no admin | Its `detail` says what to do: set `HOPPYBREW_ADMIN_PASSWORD` in `.env` (and `HOPPYBREW_ADMIN_RESET=true` if the account exists but is disabled) and restart. |
| Admin password lost | Set `HOPPYBREW_ADMIN_RESET=true` and a new `HOPPYBREW_ADMIN_PASSWORD`, restart once, then set `HOPPYBREW_ADMIN_RESET=false`. |
| API answers 5xx | Check the app output and the admin log page; check the database with `docker compose -f docker-compose.example.yml exec db pg_isready -U postgres`. |
| Data looks wrong after an upgrade | Roll back as [Upgrade and roll back](../documents/guides/UPGRADE_AND_ROLLBACK.md) describes, and open an issue with the app output. |
| Home Assistant shows stale data | Check that the token in Home Assistant has not expired (default lifetime 7 days) and that `/api/homeassistant/summary` answers with it. |

More in [Troubleshooting](Troubleshooting.md).
