# API Reference

**Status:** Phase 3 (Production Backend Foundation). Source of truth is the live OpenAPI schema
at `/openapi.json` (Swagger UI at `/docs`, ReDoc at `/redoc`) — this document is a human-readable
companion, not a replacement.

The backend (`backend/app.py`) serves two independent API surfaces from one process, one port:

- **`/api/v1/*`** — new management API (this document).
- **`/v1/*`** — existing OpenAI-compatible API, unchanged, mounted from `openclaw_router`. See
  `openclaw_router`'s own docs/code for `/v1/models`, `/v1/chat/completions`, `/v1/chat/ws`.
- **`/health`** — one unified health check, `{"status": "ok"}`.

No authentication or authorization exists yet (explicitly deferred past Phase 3 — see
`docs/backend/architecture.md`). CORS is currently permissive (`allow_origins=["*"]`).

## Versioning

The management API is prefixed `/api/v1`. Breaking changes will move to `/api/v2` rather than
changing `/api/v1` response shapes in place — this is why every long-running endpoint below
returns a `job_id` instead of blocking (see "Async Jobs"): the wire contract is stable even as the
execution backend (currently in-memory) changes in later phases.

## Routers & Models

### `GET /api/v1/routers`

Lists every router the CLI's `ROUTER_REGISTRY`/`ROUTER_TRAINER_REGISTRY`/`UNSUPPORTED_ROUTERS`
knows about (reused directly, not reimplemented).

```json
{
  "routers": [
    {"name": "knnrouter", "class_name": "KNNRouter", "trainable": true, "unsupported_reason": null}
  ]
}
```

### `GET /api/v1/models?llm_data_path=...`

Lists candidate LLMs from an `llm_candidates` JSON file. Defaults to
`data/example_data/llm_candidates/default_llm.json`.

```json
{"models": [{"name": "llama-3.1-8b", "size": null, "service": null}]}
```

## Routing & Inference (Synchronous)

These call directly into `llmrouter.cli.router_inference` and block for the duration of one
routing decision or one LLM call — no job is created.

### `POST /api/v1/route`

```json
// Request
{"router": "knnrouter", "config_path": "configs/model_config_test/knnrouter.yaml", "query": "..."}

// Response
{"success": true, "query": "...", "model_name": "llama-3.1-8b", "routing_result": {...}, "error": null}
```

### `POST /api/v1/infer`

Same as `/route`, plus `max_tokens` (default 512) and `temperature` (default 0.01), and actually
calls the selected LLM. Requires `API_KEYS` to be configured for the target provider; without
them, `success: false` with a populated `error` (not a 5xx — a failed LLM call is an expected,
handled outcome, not a server error).

```json
{"success": false, "query": "...", "response": null, "model_name": "llama-3.1-8b", "error": "..."}
```

## Async Jobs

`POST /train`, `POST /benchmark`, and `POST /benchmark/compare` never block the request. Each
immediately returns `202 Accepted` with a `job_id`, and schedules the real work on FastAPI
`BackgroundTasks` via the shared `JobManager` (`backend/api/services/jobs.py`). See
`docs/backend/request_lifecycle.md` for the full sequence diagram.

### `POST /api/v1/train`

```json
// Request
{"router": "elorouter", "config_path": "configs/model_config_train/elorouter.yaml", "device": "cpu"}

// Response (202)
{"job_id": "...", "status": "queued"}
```

### `POST /api/v1/benchmark`

Mode A: evaluate one router. Internally reuses the router's already-loaded `routing_data_test`
performance/latency/token-usage data (see `backend/api/services/benchmark.py`) rather than
requiring live LLM calls — this is what makes benchmarking possible without `API_KEYS` configured.

```json
// Request
{"router": "knnrouter", "config_path": "configs/model_config_test/knnrouter.yaml", "dataset": "default", "sample_size": null}

// Response (202)
{"job_id": "...", "status": "queued"}
```

The completed job's `result` is a `BenchmarkResult`:

```json
{
  "router": "knnrouter", "dataset": "default", "num_queries": 50, "accuracy": 0.4,
  "average_latency_seconds": 1.2, "average_token_usage": 340.5,
  "routing_distribution": {"llama-3.1-8b": 30, "llama3-70b": 20},
  "failures": 0, "evaluation_summary": "..."
}
```

`BenchmarkResult` is deliberately flat and JSON-serializable so a future phase can persist it to
PostgreSQL without changing this response shape.

### `POST /api/v1/benchmark/compare`

Mode B: evaluate multiple routers and rank them.

```json
// Request
{"routers": ["knnrouter", "elorouter"], "config_paths": {"knnrouter": "...", "elorouter": "..."}, "dataset": "default"}

// Response (202)
{"job_id": "...", "status": "queued"}
```

Completed job's `result` is a `BenchmarkCompareResult`: `{"leaderboard": [BenchmarkResult, ...],
"ranking": ["knnrouter", "elorouter"]}` (best accuracy first).

### `GET /api/v1/jobs/{job_id}`

```json
{
  "job_id": "...", "job_type": "benchmark", "status": "completed",
  "created_at": 1784247952.1, "started_at": 1784247952.1, "completed_at": 1784247953.8,
  "progress": null, "result": {...}, "error": null
}
```

`status` is one of `queued`, `running`, `completed`, `failed`, `cancelled`. On failure, `error` is
`str(exception)` only — the full traceback is logged server-side, never returned to the client
(same policy as the general exception handlers, Milestone 6).

404 if `job_id` doesn't exist.

### `GET /api/v1/jobs?limit=50`

Lists jobs, newest first.

## Metrics

### `GET /api/v1/metrics`

Reuses `scripts/repo_metrics.py`'s existing computation (built in Phase 1) rather than
reimplementing repository/runtime metrics.

## Error Shape

Every non-2xx response from `/api/v1/*` uses the same shape (`backend/api/schemas/common.py`):

```json
{"error": "...", "error_type": "http_error | validation_error | internal_error", "request_id": "..."}
```

`validation_error` responses (422) additionally include a `details` array (FastAPI's own
validation error format).
