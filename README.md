# PayOps

A payments API built with FastAPI, SQLAlchemy 2 and PostgreSQL.

The database layer is synchronous and routes are plain `def` functions. See [docs/decisions/0001-sync-first.md](docs/decisions/0001-sync-first.md) for why.

## Requirements

- Python 3.14
- Docker (for PostgreSQL)

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # then set a real password
docker compose up -d        # start PostgreSQL 16
alembic upgrade head        # apply migrations (there are none yet)
```

## Run the API

```bash
uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000/docs for the interactive API docs.

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Liveness: the process is up. It never touches the database. |
| GET | `/health/ready` | Readiness: `200` if the database answers, `503` if it doesn't. |

## Tests

```bash
pytest                         # everything (needs the database running and migrated)
pytest -m "not integration"    # unit tests only, no database needed
```

- `tests/unit/` runs in memory. These tests never read `.env` and never connect to Postgres.
- `tests/integration/` uses the real Postgres container. Each test runs inside a transaction that is rolled back afterwards, so tests leave no data behind. If Postgres is down, these tests are skipped with a reason.

## Configuration

All settings come from environment variables or `.env`, and are loaded by `app/core/config.py`:

| Variable | Required | Default |
|---|---|---|
| `POSTGRES_USER` | yes | none |
| `POSTGRES_PASSWORD` | yes | none |
| `POSTGRES_DB` | yes | none |
| `POSTGRES_HOST` | no | `localhost` |
| `POSTGRES_PORT` | no | `5432` |

The app and Alembic build the database URL in the same place (`Settings.database_url`), so the URL is never duplicated.

## Database migrations

```bash
alembic revision --autogenerate -m "describe the change"   # after adding or changing a model
alembic upgrade head                                       # apply
alembic downgrade -1                                       # undo the last one
alembic check                                              # fails if models and migrations disagree
```

Always read a generated migration before applying it. There are no models or migrations yet.

## Project layout

```
app/
  main.py              builds the FastAPI app and registers the routers, nothing else
  core/
    config.py          settings from .env
  db/
    base.py            declarative Base and constraint naming convention
    session.py         engine and per-request session dependency
  api/
    router.py          collects every route module
    routes/            HTTP only
      health.py
migrations/            Alembic migrations (none yet)
docs/decisions/        architecture decision records
tests/unit/            fast, no database
tests/integration/     against real Postgres
```
