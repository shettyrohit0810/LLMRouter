# Docker Deployment Guide

**Status:** Verified in Phase 3, Milestone 8, against Docker Desktop (this environment's daemon).

## Files

- `Dockerfile` — multi-stage build.
  - **Builder stage** (`python:3.10-slim` + `build-essential`): installs the package
    (`pip install --prefix=/install .`) so the compile toolchain needed for
    `torch`/`torch-geometric`/`sentencepiece`/`protobuf` never ends up in the runtime image.
  - **Runtime stage** (`python:3.10-slim`): copies `/install` from the builder into
    `/usr/local`, then copies application source directly —
    `llmrouter/`, `openclaw_router/`, `custom_routers/`, `custom_tasks/`, `backend/`, `scripts/`,
    `configs/`, `data/`. `custom_routers/`, `custom_tasks/`, `backend/`, and `scripts/` are **not**
    packaged by `pyproject.toml`'s `[tool.setuptools.packages.find]` (which only includes
    `llmrouter*`/`openclaw_router*`); `ENV PYTHONPATH=/app` makes them importable the same way the
    local editable dev install does, without changing `pyproject.toml`.
  - No dev tooling (`ruff`, `mypy`, `pytest`) is installed in the image — those stay dev-only, per
    `pyproject.toml`'s `[project.optional-dependencies].dev`.
  - `EXPOSE 8080`; `CMD uvicorn backend.app:app --host 0.0.0.0 --port 8080`.
- `.dockerignore` — excludes VCS metadata, caches, `.venv/`, `notebooks/`, `docs/`,
  model-artifact directories (`saved_models/`, `models/`), and other non-runtime content from the
  build context.
- `docker-compose.yml` — the production service definition: builds from `Dockerfile`, publishes
  `${BACKEND_HOST_PORT:-8080}:8080` (host port configurable via env var, defaulting to 8080, since
  a fixed host-side port can collide with other services on a developer's machine), and defines a
  healthcheck against `/health`.
- `docker-compose.override.yml` — automatically layered on top of `docker-compose.yml` by
  `docker compose` (no `-f` needed) for local development: bind-mounts `llmrouter/`,
  `openclaw_router/`, `custom_routers/`, `custom_tasks/`, `backend/`, `scripts/`, `configs/` over
  the image's copies, sets `BACKEND_LOG_LEVEL=debug`, and runs `uvicorn ... --reload`.

## Usage

**Development (live-reload, override applied automatically):**

```bash
docker compose build backend
docker compose up -d backend
curl http://localhost:8080/health
docker compose logs -f backend
docker compose down
```

**Production (override explicitly excluded):**

```bash
docker compose -f docker-compose.yml up -d backend
```

This runs the image's baked-in `CMD` (no `--reload`, no bind mounts) — verified during Milestone 8
by inspecting the running container's command (`uvicorn backend.app:app --host 0.0.0.0 --port
8080`, not the override's `--reload` variant).

**If port 8080 is already in use on the host** (as it was during Milestone 8 verification in this
environment, occupied by an unrelated project's container), override the host-side port only —
the container still listens on 8080 internally:

```bash
BACKEND_HOST_PORT=8091 docker compose up -d backend
```

## What Was Verified (Milestone 8)

Against a real container (not just a `docker build` dry run):

- `GET /health` → `{"status": "ok"}`.
- `GET /api/v1/routers` → the full real router registry (not a mock).
- `GET /v1/models` → the mounted `openclaw_router` surface, unaffected by containerization.
- `GET /docs` and `GET /redoc` → both serve (200).
- `POST /api/v1/train` with a real training config (`elorouter`) → `202 {job_id, status: queued}`,
  and polling `GET /api/v1/jobs/{job_id}` showed the job transition all the way to
  `status: completed` with a populated `result` — the full async job pipeline (Milestone 2) works
  end-to-end inside the container, not just in the pytest `TestClient`.
- `docker compose`'s healthcheck reported `healthy` after the configured `start_period`.
- Prod mode (`-f docker-compose.yml`, no override) confirmed running the baked-in CMD.

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `BACKEND_HOST` | `0.0.0.0` | Bind address (see `backend/config.py`) |
| `BACKEND_PORT` | `8080` | Bind port inside the container |
| `BACKEND_LOG_LEVEL` | `info` | `configure_logging()` level |
| `BACKEND_OPENCLAW_CONFIG` | `configs/openclaw_example.yaml` | Which openclaw_router config to mount |
| `BACKEND_HOST_PORT` | `8080` | **Compose-only** — host-side port mapping, not read by the app itself |

Real LLM provider API keys (for `/api/v1/infer` and the mounted `/v1/chat/completions`) are
supplied the same way `openclaw_router` already expects — via the config file's `${ENV_VAR}`
substitution (see `configs/openclaw_example.yaml`) — not via a Docker-specific mechanism.

## Known Limitations

- No non-root `USER` directive yet — the container currently runs as root, consistent with this
  being a Phase 3 foundation rather than a hardened production image; revisit alongside the
  authentication work called out in `docs/backend/architecture.md`.
- No multi-arch build pinning — built and verified on this environment's Docker Desktop
  (`linux/arm64` on this machine); cross-platform image publishing is out of scope for Phase 3.
- `data/` (~260MB) is copied into the image as-is for router configs that reference example
  datasets; a future phase could separate this into a mounted volume or a smaller
  runtime-only data subset.
