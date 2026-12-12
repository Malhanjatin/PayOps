# PayOps

A payments API built with FastAPI, SQLAlchemy 2 and PostgreSQL.

The database layer is synchronous and routes are plain `def` functions. See [docs/decisions/0001-sync-first.md](docs/decisions/0001-sync-first.md) for why.

## Requirements

- Python 3.14
- Docker

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Set your database credentials in .env

docker compose up -d
alembic upgrade head
```

## Run the API

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API documentation.

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Liveness: the process is up. |
| GET | `/health/ready` | Readiness: checks database connectivity. |

## Tests

```bash
pytest
pytest -m "not integration"
```

- `tests/unit/` contains unit tests that don't require PostgreSQL.
- `tests/integration/` contains tests against PostgreSQL.

## Configuration

Settings are loaded from environment variables or `.env` through `app/core/config.py`.

| Variable | Required | Default |
|---|---|---|
| `POSTGRES_USER` | Yes | None |
| `POSTGRES_PASSWORD` | Yes | None |
| `POSTGRES_DB` | Yes | None |
| `POSTGRES_HOST` | No | `localhost` |
| `POSTGRES_PORT` | No | `5432` |

The application and Alembic use the same database URL configuration.

## Database migrations

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
alembic downgrade -1
alembic check
```

Always inspect generated migrations before applying them.

## Project layout

```text
app/
  main.py
  core/
    config.py
  db/
    base.py
    session.py
  api/
    router.py
    routes/
      health.py

migrations/
docs/decisions/
tests/unit/
tests/integration/
```