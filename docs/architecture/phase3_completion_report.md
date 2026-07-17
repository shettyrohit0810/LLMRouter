# Phase 3 Completion Report: Production Backend Foundation

**Status:** Complete. All 11 milestones (M0–M10) executed sequentially, each committed
individually after passing its own validation. Per the approved Phase 3 spec, this is the stopping
point — Phase 4 has not been started and requires separate approval.

## Objective, Restated

Transform the CLI-only `LLMRouter` library into a single production backend deployable — not
microservices — hosting both a new management REST API and the existing OpenAI-compatible API
under one FastAPI application, one process, one port. No routing/training/evaluation logic was
reimplemented; every `/api/v1/*` handler is a thin wrapper over an existing `llmrouter` function.

## Commit History (`4b003a3` → `9387a1e`, 11 commits)

| Commit | Milestone | Summary |
|---|---|---|
| `6a7fd82` | M0 | Migration doc: current/desired architecture, verified interface signatures |
| `9154fcb` | M1 | FastAPI skeleton, mounts unmodified `openclaw_router` |
| `a18120d` | M2 | `Job`/`JobStore` (Protocol)/`JobManager` in-memory background-job abstraction |
| `e4c1455` | M3 | Pydantic request/response/error schemas, `/api/v1` router scaffold |
| `60b2907` | M4 | All management endpoints: routers, models, route, infer, train, benchmark, benchmark/compare, jobs, metrics |
| `553e319` | M5 | Structured JSON logging with `contextvars`-threaded request ID |
| `b6ba811` | M6 | Centralized exception handlers, uniform `{error, error_type, request_id}` shape |
| `4d6e64d` | M7 | Request logging/timing, CORS, gzip, graceful lifespan |
| `f5f9d1b` | M8 | Multi-stage Dockerfile, docker-compose (prod) + override (dev) |
| `df3951a` | M9 | Mounted-surface + OpenAPI coverage tests |
| `9387a1e` | M10 | Full documentation set; fixed a real mypy type error found by the M10 tooling pass |

44 files changed, 3,689 insertions across Phase 3; zero lines changed in `llmrouter/` or
`openclaw_router/` at every single commit (`git diff <parent> --stat -- llmrouter/
openclaw_router/` was empty after every milestone).

## Bugs Found and Fixed

One real bug, found by `mypy --follow-imports=silent backend/` during Milestone 10's tooling pass
(not present in earlier milestones' lighter mypy runs, since this was the first "run mypy on the
whole `backend/` package" pass): all three async endpoints (`train`, `benchmark`,
`benchmark/compare`) called `manager.submit(job_type, lambda: None)` with a placeholder lambda
before the real execution closure (`_run`) existed, which mismatched `JobManager.submit`'s
declared `Callable[[], Dict[str, Any]]` signature. Fixed by reordering each handler to define
`_run` first and pass it to both `submit()` and the `BackgroundTasks` callback — no behavioral
change, since `submit()` never actually invoked its `fn` argument (it only used `job_type` to
create the `Job` record); the fix restores type correctness without changing runtime behavior.
Verified via full `mypy backend/` (0 errors after) and the full `tests/backend/` suite (unchanged,
17 passed).

## API Endpoint Summary

Full detail in `docs/api/README.md`. 11 management endpoints under `/api/v1/*`, plus `/health` and
the mounted `openclaw_router` surface (`/v1/models`, `/v1/chat/completions`, `/v1/chat/ws`, its own
`/health` — shadowed by the backend's):

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/v1/routers` | List registered routers (sync) |
| GET | `/api/v1/models` | List candidate LLMs from a JSON file (sync) |
| POST | `/api/v1/route` | Route one query, no LLM call (sync) |
| POST | `/api/v1/infer` | Route + call the selected LLM (sync) |
| POST | `/api/v1/train` | Train a router (async, 202 + job_id) |
| POST | `/api/v1/benchmark` | Evaluate one router (async, 202 + job_id) |
| POST | `/api/v1/benchmark/compare` | Evaluate + rank multiple routers (async, 202 + job_id) |
| GET | `/api/v1/jobs/{job_id}` | Poll a job's status/result/error |
| GET | `/api/v1/jobs` | List jobs, newest first |
| GET | `/api/v1/metrics` | Repo/runtime metrics (reuses `scripts/repo_metrics.py`) |
| GET | `/health` | `{"status": "ok"}` |

Every endpoint is present in `/openapi.json` (verified by
`tests/backend/test_openapi.py::test_openapi_schema_covers_all_management_paths`), and both
Swagger `/docs` and ReDoc `/redoc` serve.

## Performance Comparison: Direct Library Call vs. REST Wrapper

Measured in this environment (CPU, trained `knnrouter`, 10-call average after a warm-up call, same
query each time):

| Path | Time/call |
|---|---|
| Direct Python: `load_router()` + `route_query()` | 1077.7 ms |
| `POST /api/v1/route` via `TestClient` (in-process, no network) | 1082.6 ms |
| **REST overhead** | **~4.9 ms (~0.5%)** |

The ~1.08s is entirely `load_router()` re-loading the pickled model and its Longformer embedding
backbone from disk on every single call — a pre-existing library behavior, not something Phase 3
introduced (the REST handler calls `load_router`/`route_query` exactly once per request, with no
caching, matching the CLI's own per-invocation behavior). The FastAPI/Starlette/middleware stack
itself adds under 5ms, confirming the "thin interface over existing code" design goal was met.
Router-instance caching across requests (to eliminate the 1s reload) is a Phase 4 candidate — it
was explicitly out of scope for Phase 3 (no mention of a router cache in the approved milestones)
and changes correctness semantics (stale model reuse across requests) enough to warrant its own
design discussion rather than an incidental Phase 3 change.

## Architecture Documentation Updates

- `docs/migration/phase2_to_phase3.md` (M0) — target architecture, written before implementation.
- `docs/backend/architecture.md` (M10) — what was actually built: mount rationale, route-ordering
  guarantee, middleware stack, job system, explicit known limitations.
- `docs/backend/request_lifecycle.md` (M10) — 3 Mermaid sequence diagrams (sync request,
  background job, error path), each rendered with `mermaid-cli` to confirm valid syntax.
- `docs/architecture/high_level.md` — one new short subsection linking to the above; no existing
  Phase 1/2 content altered.

## OpenAPI Notes

- Swagger (`/docs`) and ReDoc (`/redoc`) both serve and list all 10 `/api/v1/*` paths + `/health`.
- **Known limitation, not fixed:** Starlette does not merge a mounted sub-application's routes
  into the parent's `/openapi.json`. `openclaw_router`'s `/v1/*` routes are fully reachable and
  functional (verified via `tests/backend/test_openai_compat.py`) but absent from the generated
  schema/Swagger UI. Fixing this would require either duplicating `openclaw_router`'s route
  definitions into the parent app or patching its source — both excluded by "must not be
  rewritten." Documented rather than worked around.

## Docker Guide

Summarized in `docs/deployment/docker.md`. Multi-stage build (`python:3.10-slim` builder with
`build-essential`, slim runtime stage); `PYTHONPATH=/app` makes `custom_routers/`, `custom_tasks/`,
`backend/`, and `scripts/` importable without adding them to `pyproject.toml`'s package-discovery
list. Verified against a real running container in this environment: `/health`, `/api/v1/routers`,
`/v1/models` (mounted surface) all responded correctly; a real end-to-end `/api/v1/train` job
(`elorouter`) went `queued → completed` inside the container; `/docs`/`/redoc` served; the compose
healthcheck reported `healthy`; prod mode (`docker-compose.yml` alone, no override) ran the
baked-in `CMD` without `--reload`.

## Remaining Tech Debt (Explicit, Not Silently Deferred)

1. **No authentication/authorization** on either API surface. Explicitly out of scope for Phase 3
   per the approved spec; CORS is currently permissive (`allow_origins=["*"]`) to match — should
   be tightened alongside adding auth, not independently.
2. **In-memory job store only.** Job history does not survive a process restart and isn't shared
   across multiple backend instances. Behind the `JobStore` Protocol specifically so this can
   change (Redis/Celery-backed) without any client-visible API change.
3. **Mounted sub-app routes absent from `/openapi.json`** (see OpenAPI Notes above).
4. **No router-instance caching** — every `/route`/`/infer`/`/train` call reloads the model from
   disk (see Performance Comparison above). Pre-existing library behavior, not Phase 3 scope.
5. **No rate limiting or request-size limits** beyond FastAPI/Starlette defaults.
6. **Docker image runs as root** — no non-root `USER` directive yet.
7. **`/api/v1/metrics` has no caching** — `scripts/repo_metrics.py` walks the filesystem/git
   history on every call; fine for occasional use, not designed for polling/dashboards.
8. **No multi-arch Docker build pinning** — built and verified only against this environment's
   Docker Desktop (`linux/arm64`).

## Phase 4 Recommendations

In rough priority order, based on the tech debt above and the explicit Phase 3 design decisions
that were scoped specifically to be swappable later:

1. **Authentication/authorization**, paired with tightening CORS — the biggest gap for any
   real deployment, and every other recommendation below assumes it eventually sits behind auth.
2. **Persistent job store** (Redis or PostgreSQL-backed, behind the existing `JobStore` Protocol)
   — restores job history across restarts and enables multi-instance deployment; the interface
   contract was designed in M2 specifically to make this a drop-in change.
3. **`BenchmarkResult` persistence** (PostgreSQL) — the schema was deliberately kept flat/
   JSON-serializable in M3/M4 for exactly this; enables experiment tracking/dashboards/model
   comparison over time, per the original Phase 3 clarifying-question answer about benchmark's
   long-term direction.
4. **Router-instance caching** with an explicit invalidation/reload strategy — would cut
   `/route`/`/infer` latency from ~1.08s to near-zero for repeated calls against the same
   router+config, at the cost of needing a cache-invalidation story for retraining.
5. **Rate limiting and request-size limits.**
6. **Non-root Docker user**, plus multi-arch build if deployment targets more than this
   environment's architecture.
7. Revisit the mounted-OpenAPI-schema limitation if/when consumer tooling (generated SDKs, API
   gateways) actually needs `/v1/*` discoverable via `/openapi.json`.

## Final Validation Summary

- `ruff check backend/` — all checks passed.
- `ruff format --check backend/` — all 25 files already formatted.
- `mypy --follow-imports=silent backend/` — 0 errors, 25 source files checked.
- `pytest tests/backend/` — 17 passed.
- `pytest tests/` (excluding `gpu`/`external_api`/`gated_model`/`external_repository`/`manual`) —
  68 passed, 10 deselected.
- `git diff 4b003a3 --stat -- llmrouter/ openclaw_router/` — empty at every milestone and at the
  end of Phase 3.
- Docker: dev mode (override, `--reload`) and prod mode (no override) both built and ran
  successfully; real end-to-end requests validated against the live container, not just
  `TestClient`.
- All 6 Mermaid diagrams across Phase 3 docs (`docs/migration/phase2_to_phase3.md`,
  `docs/backend/architecture.md` ×2, `docs/backend/request_lifecycle.md` ×3) rendered
  successfully with `mermaid-cli`.

---

**Per the approved Phase 3 spec: stopping here. Phase 4 has not been started and awaits explicit
approval.**
