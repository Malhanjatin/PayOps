# How Docker runs PayOps

This guide explains how the `api` and `db` containers find and talk to each other, what Docker does at each step, and why teams use containers at all. Every name, port and address below comes from this project's real setup.

---

## 1. The picture

```
┌─────────────────────────────── Your Mac ───────────────────────────────┐
│                                                                         │
│  Browser / curl / VS Code / pytest on the Mac                           │
│        │                         │                                      │
│  localhost:8000            localhost:5432                               │
│        │                         │          (published ports)           │
│ ┌──────┼─────────────────────────┼─── Docker Desktop (Linux VM) ──────┐ │
│ │      ▼                         ▼                                    │ │
│ │  ┌──────────────┐   db:5432   ┌──────────────┐                      │ │
│ │  │  api         │ ──────────► │  db          │                      │ │
│ │  │  container   │             │  container   │                      │ │
│ │  │ 172.18.0.3   │             │ 172.18.0.2   │                      │ │
│ │  │ uvicorn:8000 │             │ postgres:5432│                      │ │
│ │  └──────┬───────┘             └──────┬───────┘                      │ │
│ │         │  network: payops_default (bridge)                         │ │
│ │         │                            │                              │ │
│ │   bind mounts                  named volume                         │ │
│ │   ./app, ./tests, ...          payops_payops_pgdata                 │ │
│ └─────────┼────────────────────────────┼──────────────────────────────┘ │
│           ▼                            ▼                                │
│   your source files              database files (kept by Docker,        │
│   (edit in VS Code)              survive container restarts)            │
└─────────────────────────────────────────────────────────────────────────┘
```

There are two separate ways in:

| From | To reach the database | To reach the API |
|---|---|---|
| **Your Mac** | `localhost:5432` | `localhost:8000` |
| **Inside the `api` container** | `db:5432` | `localhost:8000` (itself) |

Most container networking confusion comes from mixing up these two rows.

---

## 2. Key words

- **Image:** a read-only package that holds an operating system's files, Python, your dependencies and your code. It's built from the `Dockerfile`. Ours is `payops-api:dev`. The database uses the official `postgres:16` image.
- **Container:** a running instance of an image. It's an isolated process with its own filesystem, its own network address and its own process list. `payops-api-1` and `payops-db-1` are the two containers here.
- **Docker Compose:** a tool that reads `docker-compose.yaml` and starts several containers together, with the networks, volumes and settings they need. One command, `docker compose up`, starts the whole system.
- **Service:** one entry under `services:` in the compose file, here `db` and `api`. Compose turns each service into one or more containers.
- **Docker Desktop:** on a Mac, containers can't run directly, because they need a Linux kernel. Docker Desktop runs a small Linux virtual machine, and every container lives inside it. That's why the image is built for `arm64` *Linux*, not macOS.

---

## 3. How the `api` container finds the database

### Step 1: Compose creates a private network

When you run `docker compose up`, Compose creates a network named `<project>_default`. The project name comes from the folder name, so here it's `payops_default`:

```
$ docker network ls --filter name=payops
payops_default bridge
```

It's a **bridge** network: a virtual switch inside Docker's Linux VM. Every service in the compose file is plugged into it and gets a private IP address:

```
payops-db-1   172.18.0.2/16
payops-api-1  172.18.0.3/16
```

### Step 2: Docker's built-in DNS turns the service name into an IP

You never write `172.18.0.2` anywhere. The IPs can change every time containers are recreated. Docker runs a small DNS server for the network and registers every container under its **service name**:

```
payops-db-1  aliases=[payops-db-1 db ...]
payops-api-1 aliases=[payops-api-1 api ...]
```

So inside the `api` container, the name `db` resolves to the database container:

```
$ docker compose exec api python -c "import socket; print(socket.gethostbyname('db'))"
db -> 172.18.0.2
```

That's why the database host is simply `db`. Name a service `postgres` and the hostname becomes `postgres`.

### Step 3: the app is told to use `db:5432`

The app builds its database URL from settings in `app/core/config.py`. On your Mac they come from `.env`: `localhost`, plus the port you published. Inside the container that would be wrong, because `localhost` inside a container means *the container itself*, and nothing listens on 5432 in the `api` container.

So the `api` service overrides two values:

```yaml
api:
  env_file: .env              # user, password, database name (and the Mac values)
  environment:
    POSTGRES_HOST: db         # the service name, resolved by Docker DNS
    POSTGRES_PORT: "5432"     # the port Postgres listens on INSIDE its container
```

`environment:` beats `env_file:`, and real environment variables beat `.env` in pydantic-settings. So the container ends up with:

```
url  : postgresql+psycopg://payops_dev:***@db:5432/payops
```

### Step 4: the connection

```
api container                         db container
─────────────                         ────────────
SQLAlchemy engine
  → psycopg connects to "db"
  → Docker DNS: db = 172.18.0.2
  → TCP to 172.18.0.2:5432  ───────►  postgres listening on 5432
                                       checks user/password
  ◄─────────────────────────────────  result of SELECT 1
/health/ready returns 200
```

This traffic never leaves Docker's private network. It doesn't go through your Mac or through the published port.

---

## 4. Published ports: how your Mac gets in

Containers are private by default. `ports:` opens a door from your Mac into a container:

```yaml
db:
  ports:
    - "${POSTGRES_PORT}:5432"   # MAC_PORT : CONTAINER_PORT
api:
  ports:
    - "8000:8000"
```

Read `"A:B"` as "**port A on my Mac** forwards to **port B in the container**."

- `localhost:8000` on your Mac reaches uvicorn on port 8000 in `api`.
- `localhost:5432` on your Mac reaches Postgres on port 5432 in `db`.

**Why `POSTGRES_PORT` must never be used inside the container:** if you changed `.env` to `POSTGRES_PORT=5433` (say, because another Postgres already uses 5432 on your Mac), the left side becomes 5433, but Postgres *inside* its container still listens on 5432. Containers talk to each other on the right-hand side. That's why the `api` service hard-codes `POSTGRES_PORT: "5432"`.

**Why uvicorn listens on `0.0.0.0`:** `127.0.0.1` inside a container accepts connections only from inside that container. The forwarded traffic from your Mac arrives on the container's network interface, so the server must listen on all interfaces (`0.0.0.0`).

> Think of it like a building. Containers on the same network are rooms on the same floor, and they call each other by name (`db`). A published port is the front door with a street number (`localhost:5432`). Visitors from outside need the street number, and people inside just walk down the hall.

---

## 5. Startup order and healthchecks

A container being *started* doesn't mean the program inside is *ready*. Postgres takes a few seconds to accept connections.

**The `db` healthcheck** (in `docker-compose.yaml`):
```yaml
healthcheck:
  test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
  interval: 5s
```
Every 5 seconds, Docker runs `pg_isready` inside the db container. Its status goes `starting`, then `healthy` (or `unhealthy`).

**`depends_on` with a condition:**
```yaml
api:
  depends_on:
    db:
      condition: service_healthy
```
Compose doesn't start `api` until `db` is **healthy**. You saw this in the startup output:
```
Container payops-db-1 Waiting
Container payops-db-1 Healthy
Container payops-api-1 Started
```

**The `api` healthcheck** (in the `Dockerfile`):
```dockerfile
HEALTHCHECK CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
```
Docker runs this inside the api container every 10 seconds. It uses Python's built-in `urllib`, so curl doesn't need to be installed. It calls `/health` (liveness) rather than `/health/ready`, because an API whose database is briefly down isn't broken itself, and restarting it wouldn't help.

`docker compose ps` shows the result: `Up ... (healthy)`.

---

## 6. Where the data and the code live

Containers are meant to be disposable. Anything written inside a container's own filesystem is lost when the container is removed. Two kinds of mount solve this.

### Named volume: the database's data
```yaml
db:
  volumes:
    - payops_pgdata:/var/lib/postgresql/data
```
- Docker creates and manages a storage area, which shows up as `payops_payops_pgdata` (the project name plus the volume name).
- Postgres writes its files to `/var/lib/postgresql/data`, which is really that volume.
- Stop, restart, rebuild or even remove the `db` container, and the data is still there.
- The data is lost only if the **volume** is deleted, for example with `docker compose down -v` or `docker volume rm`. **Never run those on this project unless you mean to erase the database.**

### Bind mounts: your code
```yaml
api:
  volumes:
    - ./app:/app/app
    - ./migrations:/app/migrations
    - ./tests:/app/tests
    - ./alembic.ini:/app/alembic.ini
    - ./pytest.ini:/app/pytest.ini
```
- A bind mount makes a folder **on your Mac** appear inside the container. It's the same files, not a copy.
- You edit `app/main.py` in VS Code, the container sees the change instantly, and `uvicorn --reload` restarts the server:
  ```
  WatchFiles detected changes in 'app/...'. Reloading...
  ```
- Only these five paths are mounted, so your `.env` (the secrets) and your macOS `.venv` never appear inside the container.

| | Named volume | Bind mount |
|---|---|---|
| Who manages it | Docker | You (it's a normal folder) |
| Used here for | Postgres data | Source code for hot reload |
| Survives the container being removed | Yes | Yes (it's your files) |
| Typical in production | Yes (or a managed database) | No: production bakes the code into the image |

---

## 7. How the `api` image is built

`docker compose build api` reads the `Dockerfile` from top to bottom. Each instruction produces a **layer**, and Docker caches layers:

```
FROM python:3.14.3-slim          ← official Python on slim Debian (Linux arm64)
ENV ...                          ← no .pyc files, unbuffered logs
WORKDIR /app
RUN create user "app", chown /app
COPY requirements.txt .          ┐ these layers change only when
RUN pip install -r requirements  ┘ requirements.txt changes (cached otherwise)
COPY --chown=app:app . .         ← your code (changes often, so it comes last)
USER app                         ← the server runs as non-root
HEALTHCHECK ...
CMD uvicorn ...                  ← default command (compose overrides it with --reload)
```

Because dependencies are installed **before** the code is copied, editing code reuses the cached `pip install` layer. The first build took about 110 seconds, and rebuilds after a code change take a few seconds.

`.dockerignore` keeps `.env`, `.venv`, `.git` and caches out of the build, so **no secret is ever stored in the image**.

---

## 8. What happens on `docker compose up -d`

1. **Read** `docker-compose.yaml`, and substitute `${POSTGRES_...}` values from `.env`.
2. **Network:** create `payops_default` if it doesn't exist.
3. **Volume:** create `payops_payops_pgdata` if it doesn't exist. If it exists, reuse it with all its data.
4. **Images:** pull `postgres:16` if missing, and build `payops-api:dev` if missing.
5. **Start `db`:** attach it to the network with the DNS name `db`, mount the volume, and publish the port.
   - On the very first start with an empty volume, Postgres creates the user, password and database from the `POSTGRES_*` variables.
   - On later starts, it ignores them and uses what's already in the volume.
6. **Wait:** run `pg_isready` until `db` is `healthy`.
7. **Start `api`:** attach it to the network with the DNS name `api`, load `env_file`, apply the `environment:` overrides, mount the source folders, publish 8000, and run `uvicorn --reload`.
8. **Monitor:** run both healthchecks on their intervals.

Compose only recreates a container if its configuration or image changed. That's why adding the `api` service didn't restart `db`.

**One-off commands** work the same way, in a temporary container:
```
docker compose run --rm api alembic upgrade head
```
This creates a fresh container from the `api` service (same image, network, environment and mounts), runs the command, and deletes the container (`--rm`). That's why Alembic in the container automatically uses `db:5432`.

---

## 9. Why Docker? (And when you don't need it)

### Problems it solves

**1. "It works on my machine."**
Without containers, every developer and every server installs Python, Postgres and system libraries by hand, and the versions drift apart. Here, everyone gets *exactly* Python 3.14.3, Postgres 16, and the same pinned packages, because they're defined in files in the repository.

**2. One command to get the whole system.**
A new teammate runs `docker compose up -d` and has the API and a database running, with no "install Postgres, create a user, create a database" checklist.

**3. Isolation.**
PayOps's Postgres doesn't conflict with another project's Postgres on your Mac. Each has its own container, data and network. Removing a project's containers leaves nothing behind on your system, unless you keep the volume on purpose.

**4. The environment is part of the code.**
The `Dockerfile` and `docker-compose.yaml` are reviewed, versioned and changed through git like any other code. You can see exactly what the system needs to run.

**5. Development looks like production.**
The app runs on Linux in a container locally, just as it would on a server. Bugs that only appear on Linux, in a different Python build or with a different Postgres version show up on your laptop instead of in production.

**6. Build once, run anywhere.**
In production, the same image that passed tests in CI is the one that's deployed. Container platforms (Kubernetes, AWS ECS, Google Cloud Run, Fly.io and others) all run container images, and use healthchecks like ours to restart broken instances and route traffic only to healthy ones.

**7. Safer defaults.**
The app runs as a non-root user, with only what it needs installed, and secrets kept out of the image.

### What it costs
- **More to learn:** images, containers, networks, volumes, and the "Mac vs container" difference in section 4.
- **Some overhead on a Mac:** containers run in a Linux VM, which uses memory (about 3.8 GB is allocated here). File sharing through bind mounts is slower than native disk.
- **A new way to make mistakes:** for example, `docker compose down -v` deletes your database volume.

### Is it needed in "every good system"?
Not every system, but most backend services that a team builds and deploys benefit from it. A small script, a library, or a project deployed to a platform that builds from source can do fine without it.

For PayOps, a service with a database that you'll test, share and eventually deploy, containers are the standard choice, because they make the setup **reproducible, isolated and the same everywhere**.

---

## 10. Try it yourself

```bash
# See both containers, their health and ports
docker compose ps

# See the private network and each container's IP
docker network inspect payops_default --format '{{range .Containers}}{{.Name}} {{.IPv4Address}}{{"\n"}}{{end}}'

# Resolve "db" from inside the api container
docker compose exec api python -c "import socket; print(socket.gethostbyname('db'))"

# See the URL the app uses inside the container (password is masked)
docker compose exec api python -c "from app.core.config import get_settings; print(get_settings().database_url)"

# Compare with the URL on your Mac
.venv/bin/python -c "from app.core.config import get_settings; print(get_settings().database_url)"

# Watch the API logs (Ctrl+C to stop following)
docker compose logs -f api

# Show the last healthcheck results for the api
docker inspect payops-api-1 --format '{{range .State.Health.Log}}{{.ExitCode}} {{.End}}{{"\n"}}{{end}}'

# Open a Postgres shell inside the db container
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

# See readiness fail and recover (briefly stops the database; data is safe)
docker compose stop db      # /health/ready -> 503
docker compose start db     # /health/ready -> 200 again
```
