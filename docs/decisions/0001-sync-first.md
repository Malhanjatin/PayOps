# 0001: Sync-first database layer and `def` routes

- **Status:** Accepted
- **Date:** 2026-11-28

## Context

PayOps is a FastAPI service backed by PostgreSQL. FastAPI supports two styles of route:

- `async def` routes, which need an async database driver and an async SQLAlchemy session all the way down. Any blocking call inside them stalls the whole event loop.
- Plain `def` routes, which FastAPI runs in a thread pool. They can use ordinary synchronous SQLAlchemy and psycopg.

The project is early. The main risks are getting the data model and the payment rules right, not handling very high numbers of concurrent connections.

## Decision

- Routes are plain `def` functions.
- The database layer is synchronous: SQLAlchemy 2.x `Engine` and `Session` with the psycopg 3 driver (`postgresql+psycopg://`).
- Each request gets one `Session` through a FastAPI dependency (`app.db.session.get_session`). The session is closed when the request ends.
- Alembic migrations use the same synchronous engine and the same `Settings`.

## Consequences

**Good**

- Simpler code and simpler tests. There's no `await`, no event-loop fixtures, and the TestClient works directly.
- No risk of a blocking call freezing the event loop by accident.
- SQLAlchemy's sync API is the most documented and the most widely used.

**Costs**

- Each in-flight request takes a worker thread and a pooled connection. The thread pool and the connection pool cap concurrency.
- Moving to async later means changing the session dependency, the queries and the tests.

## When to revisit

Revisit this decision if PayOps needs long-lived connections (WebSockets or streaming), many slow outbound HTTP calls per request, or concurrency beyond what the thread pool and the connection pool can serve.
