# `data/` — sample & scraped datasets

This directory holds **static sample data** for local development and for trying
the imports. It is not a runtime data store and must never contain database
dumps, anything with real user data, or data copied from third parties.

## Contents

| Path | What it is |
|------|------------|
| `recipes.xml` | Three made-up BeerXML 1.0 recipes (all grain, with style, mash, water and fermentation) to try **Import BeerXML** |
| `hops.xml`, `fermentables.xml` | Small BeerXML ingredient lists written for this project |

All three files were written for HoppyBrew (no real brewers, shops or third-party
sample files) and may be reused freely.

## Not tracked

Database dumps and backups are intentionally **not** committed (see `.gitignore`):

- `*.sql` dumps and the `data/backups/` directory are ignored so that password
  hashes / device tokens can never leak into git history once real users exist.
- Bulk exports (`Brewfather_EXPORT_*.json`) are ignored as well.

If you need a database dump locally, keep it under `data/backups/` — it stays untracked.

## Appendix: inspecting the dev database with PgAdmin

(Moved here from the previous, mislabeled README.)

```bash
docker run \
  -p 5050:80 \
  -e "PGADMIN_DEFAULT_EMAIL=name@example.com" \
  -e "PGADMIN_DEFAULT_PASSWORD=admin" \
  -d dpage/pgadmin4
```

Open PgAdmin on `localhost:5050`, then add a server:

```
name:     container-postgresdb
host:     host.docker.internal
database: postgres
user:     postgres
password: admin
```

Reference: https://stackoverflow.com/questions/25540711/docker-postgres-pgadmin-local-connection
