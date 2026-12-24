# AI Agent Coordination Index

Use this file as the single jump-off point for AI/agent coordination on HoppyBrew.
Keep it short; link to the detailed sources of truth. Human contributors start in
[README.md](README.md).

## Project Snapshot (tech + ports)
- Backend: FastAPI served via uvicorn; default port 8000 (`services/backend`).
- Frontend: Nuxt 4 + shadcn UI; default port 3000 (`services/nuxt3-shadcn`).
- DB: PostgreSQL preferred; SQLite allowed for light/single-node use. Tests use
  in-memory SQLite with a shared StaticPool.
- Tooling: GitHub CLI, Docker, standard make/pytest scripts.

## Primary Sources
- Human entry point: [README.md](README.md)
- Roadmap: [ROADMAP.md](ROADMAP.md)
- Testing strategy: [TESTING_STRATEGY.md](TESTING_STRATEGY.md)
- AI/legal status: [documents/legal/AI_GENERATED_STATUS.md](documents/legal/AI_GENERATED_STATUS.md)

## Live GitHub Data (do not pin here)
- Open PRs / issues / project board are volatile — read them from GitHub, not from
  durable docs. Never pin a "current branch/PR" in this file; that state belongs in
  the relevant issue or PR. Labels, milestones and order:
  [.github/LABELS.md](.github/LABELS.md).
- Something found on the way (a bug next door, a side effect, an idea) becomes an
  issue with the label `follow-up`, checked first, not part of the same change.
- Wiki: canonical on GitHub; its pages are kept in [wiki/](wiki/).

## Quickstart (backend)
```bash
cd services/backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:////tmp/hoppybrew.db   # or postgresql+psycopg://user:pass@host:5432/hoppybrew
export SECRET_KEY=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')
uvicorn main:app --host 0.0.0.0 --port 8000
pytest            # run from services/backend with the venv active
```

## Quickstart (frontend)
```bash
cd services/nuxt3-shadcn
yarn install --frozen-lockfile
yarn run dev --host 0.0.0.0 --port 3000
```

## Update Protocol
- When you change plans, update [ROADMAP.md](ROADMAP.md) and reference the issue.
- Put the reasoning and the proof for a change in its PR description and issue,
  not in dated files in the tree.
- Preserve ASCII; avoid emojis to maximize portability across tools.
