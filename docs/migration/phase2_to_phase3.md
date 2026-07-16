# Migration Guide: Phase 2 → Phase 3

**Status:** Phase 3 in progress. This document is written before any Phase 3 implementation
changes (Milestone 0's explicit requirement) and describes the target architecture Milestones
1-10 build toward.

## Current Architecture (End of Phase 2)

Per `docs/architecture/high_level.md` (Phase 1, corrected through Phase 2):

- **`llmrouter/`** — the installable library. 18 built-in routing algorithms behind a shared
  `MetaRouter`/`BaseTrainer` contract, a plugin system for external routers, a 3-step data
  generation pipeline, and a CLI (`llmrouter train/infer/chat/list-routers/serve`).
- **`llmrouter/cli/router_main.py`** — argparse dispatch; each subcommand's logic lives in its own
  module (`router_train.py`, `router_inference.py`, `router_chat.py`).
- **`openclaw_router/`** — a standalone FastAPI application (its own `create_app()`/`run_server()`
  in `openclaw_router/server.py`) providing an OpenAI-compatible `/v1/chat/completions` API. This
  is what `llmrouter serve` actually runs (`router_main.py:266`). Runtime-verified (Phase 1) to
  correctly load built-in routers via the canonical `llmrouter.cli.router_inference.
  ROUTER_REGISTRY`.
- **`llmrouter/serve/`** — a second, smaller OpenAI-compatible implementation, deprecated in
  Phase 2 (emits `DeprecationWarning`, not deleted — see
  `docs/architecture/decisions/0001-openclaw-server-deprecation.md`). Not touched by Phase 3.
- No REST surface exists for anything *other than* chat completions today — training, listing
  routers, benchmarking, and inspecting metrics are all CLI-only operations.

## Desired Architecture (End of Phase 3)

One FastAPI application, one ASGI deployable, one port, hosting two API surfaces that share a
single middleware/logging/error-handling/configuration stack:

```mermaid
graph TD
    Users["Users"] --> App["FastAPI Application (backend/app.py)"]
    App --> Mgmt["Management API (/api/v1/*)"]
    App --> OpenAI["OpenAI-Compatible API (/v1/*)"]
    Mgmt --> Core["LLMRouter Core (llmrouter/*)"]
    OpenAI --> OpenClaw["openclaw_router (mounted, unmodified)"]
    OpenClaw --> Core
```

- **`/api/v1/*`** — new: `routers`, `models`, `route`, `infer`, `train`, `benchmark`,
  `benchmark/compare`, `jobs`, `jobs/{id}`, `metrics`.
- **`/v1/*`** — unchanged: `openclaw_router`'s existing `/v1/models`, `/v1/chat/completions`,
  `/v1/chat/ws`, mounted as a sub-application rather than reimplemented.
- **`/health`** — one unified health check (the backend's own, registered before the
  `openclaw_router` mount so it takes precedence for that exact path — see
  `docs/backend/architecture.md` for why registration order matters here).

**Why mounting, not merging source:** `openclaw_router.create_app()` already returns a complete
`FastAPI` instance with its routes registered directly via decorators (not via an `APIRouter` that
could be trivially `include_router`'d without touching its source). FastAPI's officially
documented `app.mount(path, other_app)` composes two ASGI applications into one server process
without requiring either one's route-registration code to change — this is how Phase 3 satisfies
"integrate it as one API module" and "must not be rewritten" simultaneously. From any external
client's perspective (one TCP port, one process, one `/openapi.json` describing both surfaces via
FastAPI's mount-aware schema generation) this is a single backend, even though two `FastAPI()`
objects exist internally.

## Modules That Remain Libraries (Unchanged, Called Into)

- `llmrouter/models/*` — every router/trainer class, untouched.
- `llmrouter/cli/router_inference.py` — `load_router(router_name, config_path,
  load_model_path=None)`, `route_query(query, router_instance, router_name)`,
  `infer_query(query, router_instance, router_name, temperature=0.8, max_tokens=1024)`.
- `llmrouter/cli/router_train.py` — `train_router(router_name, config_path, device="cpu",
  verbose=True)`.
- `llmrouter/data/*`, `llmrouter/evaluation/*` — the data-generation and evaluation pipeline;
  the new benchmark orchestration service reuses `routing_data_test`'s already-computed
  performance/latency/token columns rather than re-running evaluation.
- `llmrouter/utils/*`, `llmrouter/plugin_system.py` — unchanged.
- `scripts/repo_metrics.py` — the new `/api/v1/metrics` endpoint calls its existing
  `build_metrics()` function rather than reimplementing repository introspection.

## Modules That Become API Layers

- **`openclaw_router/`** — already an API layer; Phase 3 composes it into a larger deployable
  rather than promoting it from "library" to "API" (it was already the latter).
- **New: `backend/api/routers/management.py`** — the only genuinely new API layer, and every
  handler in it is a thin adapter: parse the HTTP request into the existing function's arguments,
  call the existing function, format its return value into the HTTP response. See
  `docs/backend/architecture.md` for the full endpoint-to-function mapping table.

## Public Interfaces

- `GET /health`
- `GET /api/v1/routers`, `GET /api/v1/models`
- `POST /api/v1/route`, `POST /api/v1/infer`
- `POST /api/v1/train` → `202 {job_id, status}`
- `POST /api/v1/benchmark`, `POST /api/v1/benchmark/compare` → `202 {job_id, status}`
- `GET /api/v1/jobs/{job_id}`, `GET /api/v1/jobs`
- `GET /api/v1/metrics`
- `GET /v1/models`, `POST /v1/chat/completions`, `/v1/chat/ws` (unchanged, via the mount)
- `GET /docs`, `GET /redoc`, `GET /openapi.json` (FastAPI's automatic OpenAPI/Swagger/ReDoc)

## Internal Interfaces

- **`backend.api.services.jobs.JobManager`** — `submit(job_type, fn) -> Job` (returns immediately,
  `QUEUED`), `run(job_id, fn) -> None` (executes `fn`, updates status/result/error; intended to be
  scheduled via FastAPI `BackgroundTasks`, never called inline during request handling).
- **`backend.api.services.jobs.JobStore`** — a `Protocol` (not a base class), so a future
  Redis-backed store needs only matching methods (`create`, `get`, `update`, `list`), no
  inheritance. `InMemoryJobStore` is the only Phase 3 implementation.
- **`backend.api.services.benchmark.run_benchmark(router_name, config_path, dataset,
  sample_size) -> BenchmarkResult`** and **`run_benchmark_compare(router_configs, dataset,
  sample_size) -> List[BenchmarkResult]`** — the orchestration layer Milestone 4 builds, calling
  `load_router`/`route_single` plus the already-generated `routing_data_test` columns.

## Migration Strategy

**Additive only.** Nothing in `llmrouter/`, `openclaw_router/`, `custom_routers/`,
`custom_tasks/`, or the CLI is deleted, rewritten, or behaviorally changed by Phase 3.
`backend/` is a new top-level directory sitting alongside them. Verified at the end of every
Phase 3 milestone via `git diff <phase-3-start> --stat -- llmrouter/ openclaw_router/` returning
empty output. Existing CLI commands (`llmrouter train/infer/chat/list-routers/serve`) continue to
work exactly as before — the new backend is an additional way to reach the same underlying
functionality, not a replacement for the CLI.

**Rollout:** since this phase introduces no new required infrastructure (in-memory job store only,
per explicit instruction — no Redis/Celery/Postgres/Kafka), there is no data migration step.
Running the new `backend/` service and running the existing `llmrouter serve`/CLI commands are
both valid, independent ways to use the same underlying library; Phase 3 does not require choosing
one over the other.
