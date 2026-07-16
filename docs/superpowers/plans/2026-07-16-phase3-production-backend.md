# Phase 3 — Production Backend Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build one production-grade FastAPI backend that hosts both the existing, unmodified
`openclaw_router` OpenAI-compatible API and a new management API (routers/models/route/infer/
train/benchmark/jobs/metrics/health) under `/api/v1/`, sharing one middleware/logging/error/config
stack — without rewriting `openclaw_router`, without introducing microservices, and without any
new infrastructure beyond an in-memory job store.

**Architecture:** A single ASGI deployable (`backend/app.py`) that (a) creates its own FastAPI
instance with the new `/api/v1/*` management routes, its own middleware stack, exception handlers,
and lifespan; and (b) mounts the existing, completely unmodified `openclaw_router.create_app()`
result as a sub-application at root, so its `/v1/chat/completions` etc. paths are reachable
unchanged. Every management endpoint is a thin wrapper calling existing `llmrouter.cli.*` /
`llmrouter.models.*` functions — no routing/training/evaluation logic is reimplemented. Long-running
operations (train, benchmark) go through a generic `Job` abstraction (`JobManager` →
`JobStore` interface → in-memory implementation) so the public API shape survives a future swap to
Redis/Celery without client-visible change.

**Tech Stack:** FastAPI (already a base dependency, 0.139.0 in this venv), `pydantic` (already a
base dependency), stdlib `logging` + `contextvars` for structured logging/request IDs, FastAPI's
built-in `BackgroundTasks`, Docker (confirmed available and running in this environment —
`docker info` succeeds), `httpx`'s `TestClient` (via `fastapi.testclient`, already a transitive
dependency) for API tests.

---

## Deliverable-to-Milestone Coverage Map

| User requirement | Milestone(s) |
|---|---|
| M0: migration doc | Milestone 0 |
| M1: FastAPI backend structure, reuse business layer | Milestone 1 |
| Single app hosting openclaw_router + management API (your refinement) | Milestone 1 |
| Job abstraction, JobStore interface, in-memory only (your refinement) | Milestone 2 |
| M2: REST endpoints (health/routers/models/route/infer/train/benchmark/metrics) | Milestones 1, 4 |
| Benchmark as orchestration service, two modes, BenchmarkResult schema (your refinement) | Milestone 4 |
| M3: Pydantic request/response/error models, `/api/v1/` versioning | Milestone 3 |
| M4: Structured logging | Milestone 5 |
| M5: Centralized error handling | Milestone 6 |
| M6: Middleware (logging, timing, CORS, compression, health, graceful shutdown) | Milestone 7 |
| M7: Background tasks via JobManager, not Celery | Milestone 2 (mechanism), Milestone 4 (usage) |
| M8: Docker, dev + prod, one-command startup | Milestone 8 |
| M9: Testing, every endpoint | Milestone 9 |
| M10: Documentation (docs/api, docs/backend, docs/deployment) | Milestone 10 |
| GET /api/v1/jobs/{job_id}, GET /api/v1/jobs (your refinement) | Milestone 4 |
| Rule 8 (endpoints call existing Python APIs, no reimplementation) | Every milestone — see per-task "Reuses" line |

**Scope guardrails confirmed:** no microservices, no new datastore/broker (Redis/Celery/Postgres/
Kafka all explicitly deferred to Phase 4 per your instructions), `openclaw_router` source untouched
(verified by `git diff` in Milestone 9's final check), single deployable unit.

---

## Milestone 0: Migration Documentation

**Files:** Create `docs/migration/phase2_to_phase3.md`. No code changes.

- [ ] **Step 1: Write the migration doc** covering, in this exact structure:
  - **Current architecture**: summarize `llmrouter/` (library), `openclaw_router/` (standalone
    OpenAI-compatible FastAPI app, its own `create_app()`/`run_server()`), `llmrouter/serve/`
    (deprecated, Phase 2), the CLI (`llmrouter train/infer/chat/list-routers/serve`) — cite
    `docs/architecture/high_level.md` rather than re-deriving.
  - **Desired architecture**: one FastAPI app (`backend/app.py`) mounting the unmodified
    `openclaw_router` app at root plus new `/api/v1/*` management routes, sharing middleware/
    logging/error handling/config. Include the Mermaid diagram from your refinement (Users → FastAPI
    Application → {Management API, OpenAI-Compatible API} → LLMRouter Core).
  - **Modules that remain libraries** (untouched, called into): `llmrouter/models/*`,
    `llmrouter/cli/router_inference.py`'s `load_router`/`route_query`/`infer_query`,
    `llmrouter/cli/router_train.py`'s `load_router_and_trainer`/`train_router`,
    `llmrouter/data/*`, `llmrouter/evaluation/*`, `llmrouter/utils/*`, `llmrouter/plugin_system.py`.
  - **Modules that become API layers**: `openclaw_router/` (mounted, not rewritten — it already
    *is* an API layer, now composed rather than standalone), new `backend/api/routers/*.py`.
  - **Public interfaces**: the REST surface itself — `/health`, `/api/v1/*` (management),
    `/v1/*` (OpenAI-compatible, unchanged paths).
  - **Internal interfaces**: the exact function signatures Milestone 4's endpoints call
    (`load_router(router_name, config_path)`, `route_query(query, router_instance, router_name)`,
    `infer_query(...)`, `train_router(router_name, config_path, device, verbose)`), and the new
    `JobManager`/`JobStore` contract Milestone 2 introduces.
  - **Migration strategy**: additive only — nothing in `llmrouter/`, `openclaw_router/`, or the CLI
    is deleted or changed in Phase 3; `backend/` is a new top-level directory sitting alongside them.

- [ ] **Step 2: Self-review** — confirm no implementation-changing claims snuck in (this milestone
  is documentation-only, matching Milestone 0's explicit "no implementation changes" instruction).

**Validation:** Doc exists, covers all 7 required sections, contains the Mermaid architecture
diagram, no placeholders.

- [ ] **Commit:** `git add docs/migration/ && git commit -m "Add Phase 2→3 migration doc (architecture, interfaces, migration strategy)"`

---

## Milestone 1: FastAPI Backend Skeleton

**Files:**
- Create: `backend/__init__.py`, `backend/app.py`, `backend/config.py`,
  `backend/api/__init__.py`, `backend/api/routers/__init__.py`,
  `backend/api/services/__init__.py`, `backend/api/schemas/__init__.py`,
  `backend/api/dependencies/__init__.py`, `backend/api/middleware/__init__.py`,
  `backend/api/exceptions/__init__.py`, `backend/api/health/__init__.py`,
  `backend/api/health/routes.py`
- Modify: `pyproject.toml` (register a `[project.scripts]` entry or note the run command;
  `fastapi`/`uvicorn` are already base dependencies, no new ones needed for this milestone)

### Task 1.1: Directory skeleton and config loader

- [ ] **Step 1: Create the directory structure exactly as specified**

```
backend/
├── __init__.py
├── app.py                    # creates and returns the FastAPI app; ASGI entrypoint
├── config.py                 # BackendConfig: host/port/openclaw config path/log level
├── api/
│   ├── __init__.py
│   ├── routers/__init__.py       # (populated Milestone 4)
│   ├── services/__init__.py      # (populated Milestone 2/4)
│   ├── schemas/__init__.py       # (populated Milestone 3)
│   ├── dependencies/__init__.py  # (populated Milestone 3/4 — shared FastAPI Depends())
│   ├── middleware/__init__.py    # (populated Milestone 7)
│   ├── exceptions/__init__.py    # (populated Milestone 6)
│   └── health/
│       ├── __init__.py
│       └── routes.py             # GET /health -- built now since M1 needs a smoke-testable app
```

- [ ] **Step 2: Write `backend/config.py`**

```python
"""Backend application configuration."""
import os
from dataclasses import dataclass


@dataclass
class BackendConfig:
    host: str = "0.0.0.0"
    port: int = 8080
    log_level: str = "info"
    # Path to the openclaw_router config this backend mounts and reuses.
    openclaw_config_path: str = "configs/openclaw_example.yaml"
    # Repo root, for resolving relative paths the same way llmrouter.utils.paths does.
    repo_root: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    @classmethod
    def from_env(cls) -> "BackendConfig":
        return cls(
            host=os.environ.get("BACKEND_HOST", "0.0.0.0"),
            port=int(os.environ.get("BACKEND_PORT", "8080")),
            log_level=os.environ.get("BACKEND_LOG_LEVEL", "info"),
            openclaw_config_path=os.environ.get(
                "BACKEND_OPENCLAW_CONFIG", "configs/openclaw_example.yaml"
            ),
        )
```

- [ ] **Step 3: Write `backend/api/health/routes.py`**

```python
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Unified health check -- shadows openclaw_router's own /health once mounted
    (see backend/app.py's mount-order comment for why this one wins)."""
    return {"status": "ok"}
```

- [ ] **Step 4: Write `backend/app.py`** — the core of this milestone. Mounts the unmodified
  `openclaw_router` app; registers the new health route *before* the mount so it takes
  precedence for the exact `/health` path (Starlette/FastAPI route matching is registration-order
  dependent — routes/routers added to `app` before a `Mount` are checked first):

```python
"""Unified backend ASGI application.

Hosts two API surfaces under one deployable:
- /api/v1/*  -- new management API (this package)
- /v1/*      -- existing OpenAI-compatible API, unchanged, from openclaw_router

openclaw_router is mounted as a sub-application, not reimplemented -- zero lines
of openclaw_router/*.py change because of this backend's existence.
"""
from fastapi import FastAPI

from backend.config import BackendConfig
from backend.api.health.routes import router as health_router


def create_app(config: BackendConfig | None = None) -> FastAPI:
    config = config or BackendConfig.from_env()

    app = FastAPI(
        title="LLMRouter Backend",
        description="Production backend: management API + mounted OpenAI-compatible API",
        version="0.1.0",
    )

    # Register this backend's own routes FIRST -- Starlette checks routes in the
    # order they were added, so /health here wins over openclaw_router's own
    # /health once mounted below at the same exact path.
    app.include_router(health_router)

    # Mount the existing, unmodified OpenClaw Router app at root. Its own routes
    # (/v1/models, /v1/chat/completions, /v1/chat/ws, its own /health) remain
    # reachable at their existing paths -- nothing about openclaw_router changes.
    from openclaw_router import create_app as create_openclaw_app

    openclaw_app = create_openclaw_app(config_path=config.openclaw_config_path)
    app.mount("", openclaw_app)

    return app


app = create_app()
```

- [ ] **Step 5: Manual smoke test** — run the app and confirm both surfaces respond:

```bash
source .venv/bin/activate
pip install httpx  # if not already present as a transitive dep; check first
python -c "
from fastapi.testclient import TestClient
from backend.app import create_app
client = TestClient(create_app())
r = client.get('/health')
print('backend /health:', r.status_code, r.json())
r = client.get('/v1/models')
print('openclaw /v1/models:', r.status_code, r.json())
"
```

Expected: `/health` returns `{"status": "ok"}` (the backend's own, not openclaw's); `/v1/models`
returns openclaw's model list unchanged, proving the mount works and nothing in `openclaw_router`
needed to change.

**Validation (Milestone 1):** Both smoke-test calls succeed. `git diff -- openclaw_router/` shows
zero changes (confirms "must not be rewritten"). App is a single ASGI callable
(`backend.app:app`) — one process, one port.

- [ ] **Commit:** `git add backend/ && git commit -m "Add FastAPI backend skeleton mounting the unmodified openclaw_router app"`

---

## Milestone 2: Job Abstraction

**Files:**
- Create: `backend/api/services/jobs.py` (Job model, JobStatus enum, JobStore protocol,
  InMemoryJobStore, JobManager), `tests/backend/__init__.py`, `tests/backend/test_jobs.py`

### Task 2.1: Job model and store interface

- [ ] **Step 1: Write `backend/api/services/jobs.py`**

```python
"""Generic background-job abstraction.

Every long-running backend operation (training, benchmarking, and future
work like embedding generation) goes through this same Job/JobStore/
JobManager stack rather than being implemented ad hoc per endpoint. The
JobStore is a Protocol specifically so Phase 4 can swap InMemoryJobStore for
a Redis-backed one without any client-visible API change (see
docs/migration/phase2_to_phase3.md).
"""
import time
import traceback
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Protocol


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Job:
    job_id: str
    job_type: str  # "train" | "benchmark" | "benchmark_compare"
    status: JobStatus = JobStatus.QUEUED
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: Optional[int] = None  # 0-100 when available
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
        }


class JobStore(Protocol):
    """Interface every job-storage backend must satisfy (in-memory now, Redis-backed
    possible later without changing JobManager or any endpoint)."""

    def create(self, job_type: str) -> Job: ...
    def get(self, job_id: str) -> Optional[Job]: ...
    def update(self, job: Job) -> None: ...
    def list(self, limit: int = 50) -> List[Job]: ...


class InMemoryJobStore:
    """Phase 3's only JobStore implementation. Process-local, not persisted --
    acceptable for a single-process backend with no infrastructure beyond
    itself, per this phase's explicit "no Redis/Celery/Postgres yet" scope."""

    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}

    def create(self, job_type: str) -> Job:
        job = Job(job_id=str(uuid.uuid4()), job_type=job_type)
        self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def update(self, job: Job) -> None:
        self._jobs[job.job_id] = job

    def list(self, limit: int = 50) -> List[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:limit]


class JobManager:
    """Submits work through the JobStore rather than executing it directly --
    FastAPI route handlers call JobManager.submit(), never the JobStore or the
    underlying llmrouter function directly, so the execution mechanism
    (BackgroundTasks now, a real worker queue later) can change without
    touching endpoint code."""

    def __init__(self, store: JobStore):
        self.store = store

    def submit(self, job_type: str, fn: Callable[[], Dict[str, Any]]) -> Job:
        """Create a job and return it immediately (still QUEUED). Call
        `run(job.job_id, fn)` from a BackgroundTasks callback to execute it."""
        return self.store.create(job_type)

    def run(self, job_id: str, fn: Callable[[], Dict[str, Any]]) -> None:
        """Execute `fn`, updating the job's status/result/error/timestamps.
        Intended to be handed to FastAPI's BackgroundTasks, not called inline
        during request handling."""
        job = self.store.get(job_id)
        if job is None:
            return
        job.status = JobStatus.RUNNING
        job.started_at = time.time()
        self.store.update(job)
        try:
            result = fn()
            job.status = JobStatus.COMPLETED
            job.result = result
        except Exception as exc:
            job.status = JobStatus.FAILED
            # Never expose a raw traceback to API clients (Milestone 6's rule) --
            # store it here for server-side logs/debugging only, expose just the message.
            job.error = str(exc)
            self._log_traceback(job_id, exc)
        finally:
            job.completed_at = time.time()
            self.store.update(job)

    @staticmethod
    def _log_traceback(job_id: str, exc: Exception) -> None:
        import logging

        logging.getLogger("backend.jobs").error(
            "Job %s failed: %s\n%s", job_id, exc, traceback.format_exc()
        )


# Module-level singleton -- one JobManager per process, matching the
# single-deployable-unit architecture (no shared state across processes needed
# since Phase 3 explicitly stays single-process/in-memory).
_job_manager: Optional[JobManager] = None


def get_job_manager() -> JobManager:
    global _job_manager
    if _job_manager is None:
        _job_manager = JobManager(InMemoryJobStore())
    return _job_manager
```

- [ ] **Step 2: Write the test file**

```python
# tests/backend/test_jobs.py
import time

from backend.api.services.jobs import InMemoryJobStore, JobManager, JobStatus


def test_job_lifecycle_success():
    manager = JobManager(InMemoryJobStore())
    job = manager.submit("train", lambda: {"accuracy": 0.9})
    assert job.status == JobStatus.QUEUED

    manager.run(job.job_id, lambda: {"accuracy": 0.9})

    updated = manager.store.get(job.job_id)
    assert updated.status == JobStatus.COMPLETED
    assert updated.result == {"accuracy": 0.9}
    assert updated.started_at is not None
    assert updated.completed_at is not None


def test_job_lifecycle_failure_hides_traceback_from_result():
    manager = JobManager(InMemoryJobStore())
    job = manager.submit("benchmark", lambda: (_ for _ in ()).throw(ValueError("bad config")))

    def failing():
        raise ValueError("bad config")

    manager.run(job.job_id, failing)

    updated = manager.store.get(job.job_id)
    assert updated.status == JobStatus.FAILED
    assert updated.error == "bad config"
    assert "Traceback" not in (updated.error or "")


def test_job_store_list_orders_newest_first():
    store = InMemoryJobStore()
    j1 = store.create("train")
    time.sleep(0.01)
    j2 = store.create("benchmark")

    jobs = store.list()
    assert jobs[0].job_id == j2.job_id
    assert jobs[1].job_id == j1.job_id


def test_get_job_manager_returns_singleton():
    from backend.api.services.jobs import get_job_manager

    a = get_job_manager()
    b = get_job_manager()
    assert a is b
```

- [ ] **Step 3: Run the tests**

```bash
source .venv/bin/activate
mkdir -p tests/backend && touch tests/backend/__init__.py
pytest tests/backend/test_jobs.py -v
```

Expected: 4 passed.

**Validation (Milestone 2):** All 4 job-abstraction tests pass. `JobStore` is a `Protocol` (not a
concrete base class) so a future Redis-backed implementation needs no inheritance, just matching
methods — confirms the "swap without breaking clients" requirement structurally, not just by
intent.

- [ ] **Commit:** `git add backend/api/services/jobs.py tests/backend/ && git commit -m "Add Job/JobStore/JobManager abstraction for background operations"`

---

## Milestone 3: Pydantic Schemas and API Versioning

**Files:**
- Create: `backend/api/schemas/common.py` (ErrorResponse, shared enums),
  `backend/api/schemas/routers.py`, `backend/api/schemas/inference.py`,
  `backend/api/schemas/training.py`, `backend/api/schemas/benchmark.py`,
  `backend/api/schemas/jobs.py`
- Modify: `backend/app.py` (add an `/api/v1` `APIRouter` prefix scaffold, empty until Milestone 4
  populates it)

### Task 3.1: Common/error schema

- [ ] **Step 1: Write `backend/api/schemas/common.py`**

```python
"""Shared Pydantic models used across multiple endpoints."""
from typing import Optional

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Uniform error shape for every non-2xx response from /api/v1/*.
    Never includes a raw traceback (Milestone 6 enforces this at the
    exception-handler level; this schema is the contract that enforces it
    can't accidentally be added back)."""

    error: str = Field(..., description="Human-readable error message")
    error_type: str = Field(..., description="Short machine-readable error category")
    request_id: Optional[str] = Field(None, description="Correlates with logged request ID")
```

### Task 3.2: Router/model listing schemas

- [ ] **Step 1: Write `backend/api/schemas/routers.py`**

```python
from typing import List, Optional

from pydantic import BaseModel


class RouterInfo(BaseModel):
    name: str
    class_name: str
    trainable: bool
    unsupported_reason: Optional[str] = None


class RouterListResponse(BaseModel):
    routers: List[RouterInfo]


class ModelInfo(BaseModel):
    name: str
    size: Optional[str] = None
    service: Optional[str] = None


class ModelListResponse(BaseModel):
    models: List[ModelInfo]
```

### Task 3.3: Inference (route/infer) schemas

- [ ] **Step 1: Write `backend/api/schemas/inference.py`**

```python
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class RouteRequest(BaseModel):
    router: str = Field(..., description="Registered router name, e.g. 'knnrouter'")
    config_path: str = Field(..., description="Path to the router's YAML config")
    query: str = Field(..., min_length=1)


class RouteResponse(BaseModel):
    success: bool
    query: str
    model_name: Optional[str] = None
    routing_result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class InferRequest(BaseModel):
    router: str
    config_path: str
    query: str = Field(..., min_length=1)
    max_tokens: int = 512
    temperature: float = 0.01


class InferResponse(BaseModel):
    success: bool
    query: str
    response: Optional[str] = None
    model_name: Optional[str] = None
    error: Optional[str] = None
```

### Task 3.4: Training schemas

- [ ] **Step 1: Write `backend/api/schemas/training.py`**

```python
from pydantic import BaseModel, Field


class TrainRequest(BaseModel):
    router: str = Field(..., description="Registered, trainable router name")
    config_path: str = Field(..., description="Path to the training YAML config")
    device: str = Field("cpu", pattern="^(cpu|cuda|auto)$")


class TrainAcceptedResponse(BaseModel):
    job_id: str
    status: str = "queued"
```

### Task 3.5: Benchmark schemas (single + compare modes, per your refinement)

- [ ] **Step 1: Write `backend/api/schemas/benchmark.py`**

```python
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class BenchmarkRequest(BaseModel):
    router: str
    config_path: str = Field(..., description="Router's test-time YAML config")
    dataset: str = Field("default", description="Task/dataset filter; 'default' = all example data")
    sample_size: Optional[int] = Field(
        None, description="Cap on number of test queries evaluated; None = all"
    )


class BenchmarkCompareRequest(BaseModel):
    routers: List[str]
    config_paths: Dict[str, str] = Field(
        ..., description="router name -> its test-time YAML config path"
    )
    dataset: str = "default"
    sample_size: Optional[int] = None


class BenchmarkResult(BaseModel):
    """Structured result for a single router's benchmark run. Deliberately
    flat/JSON-serializable so a future phase can persist this to PostgreSQL
    without changing the API shape (per explicit instruction)."""

    router: str
    dataset: str
    num_queries: int
    accuracy: float
    average_latency_seconds: float
    average_token_usage: float
    routing_distribution: Dict[str, int]
    failures: int
    evaluation_summary: str


class BenchmarkResponse(BaseModel):
    job_id: str
    status: str = "queued"


class BenchmarkCompareResult(BaseModel):
    leaderboard: List[BenchmarkResult]
    ranking: List[str] = Field(..., description="Router names, best accuracy first")
```

### Task 3.6: Job schemas

- [ ] **Step 1: Write `backend/api/schemas/jobs.py`**

```python
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class JobResponse(BaseModel):
    job_id: str
    job_type: str
    status: str
    created_at: float
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: Optional[int] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class JobListResponse(BaseModel):
    jobs: List[JobResponse]
```

### Task 3.7: `/api/v1` router scaffold

- [ ] **Step 1: Update `backend/app.py`** to create an empty, versioned `APIRouter` that
  Milestone 4 populates:

```python
# Add near the top of create_app(), before the openclaw mount:
from fastapi import APIRouter

api_v1 = APIRouter(prefix="/api/v1")
# Milestone 4 populates api_v1 with the management endpoints; included here so
# the prefix and OpenAPI grouping exist from this milestone onward.
app.include_router(api_v1)
```

- [ ] **Step 2: Verify the app still starts and `/health` still works** (no endpoints added to
  `api_v1` yet, so this is a no-op check that nothing broke):

```bash
source .venv/bin/activate
python -c "
from fastapi.testclient import TestClient
from backend.app import create_app
client = TestClient(create_app())
print(client.get('/health').json())
"
```

**Validation (Milestone 3):** All 6 new schema files import cleanly
(`python -c "from backend.api.schemas import common, routers, inference, training, benchmark, jobs"`).
App still starts. No behavior change yet — schemas exist but aren't wired to endpoints until
Milestone 4.

- [ ] **Commit:** `git add backend/api/schemas/ backend/app.py && git commit -m "Add Pydantic request/response/error schemas and /api/v1 router scaffold"`

---

## Milestone 4: Management REST Endpoints

**Files:**
- Create: `backend/api/services/router_registry.py` (thin wrapper over
  `llmrouter.cli.router_inference.ROUTER_REGISTRY`/`router_train.ROUTER_TRAINER_REGISTRY`),
  `backend/api/services/benchmark.py` (the orchestration service, per your refinement),
  `backend/api/routers/management.py` (routers/models/route/infer/train/benchmark/jobs/metrics
  endpoints)
- Modify: `backend/app.py` (include the new `management` router into `api_v1`)

### Task 4.1: Router/model listing service and endpoints

**Reuses:** `llmrouter.cli.router_inference.ROUTER_REGISTRY`,
`llmrouter.cli.router_train.ROUTER_TRAINER_REGISTRY`, `router_train.UNSUPPORTED_ROUTERS` — no
new registry logic, just formatting what already exists.

- [ ] **Step 1: Write `backend/api/services/router_registry.py`**

```python
"""Thin read-only wrapper over the existing CLI registries -- no new
router-discovery logic, just formatting for the API."""
from typing import List

from backend.api.schemas.routers import ModelInfo, RouterInfo


def list_routers() -> List[RouterInfo]:
    from llmrouter.cli.router_inference import ROUTER_REGISTRY
    from llmrouter.cli.router_train import ROUTER_TRAINER_REGISTRY, UNSUPPORTED_ROUTERS

    infos = []
    seen = set()
    for name, cls in ROUTER_REGISTRY.items():
        if name in seen:
            continue
        seen.add(name)
        infos.append(
            RouterInfo(
                name=name,
                class_name=cls.__name__,
                trainable=name in ROUTER_TRAINER_REGISTRY,
                unsupported_reason=UNSUPPORTED_ROUTERS.get(name),
            )
        )
    return sorted(infos, key=lambda r: r.name)


def list_models(llm_data_path: str) -> List[ModelInfo]:
    """Reads the candidate LLM list the same way routers do (llm_data JSON)."""
    import json

    with open(llm_data_path) as f:
        data = json.load(f)
    return [
        ModelInfo(name=name, size=info.get("size"), service=info.get("service"))
        for name, info in data.items()
    ]
```

- [ ] **Step 2: Write the `/api/v1/routers` and `/api/v1/models` endpoints** (in
  `backend/api/routers/management.py`, started here and extended by later tasks in this
  milestone):

```python
"""Management API endpoints -- every handler here is a thin wrapper calling
existing llmrouter functions. No routing, training, or evaluation logic is
implemented in this module."""
from fastapi import APIRouter, Query

from backend.api.schemas.routers import ModelListResponse, RouterListResponse
from backend.api.services import router_registry

router = APIRouter(tags=["management"])


@router.get("/routers", response_model=RouterListResponse)
async def get_routers():
    return RouterListResponse(routers=router_registry.list_routers())


@router.get("/models", response_model=ModelListResponse)
async def get_models(
    llm_data_path: str = Query(
        "data/example_data/llm_candidates/default_llm.json",
        description="Path to the LLM candidates JSON file",
    ),
):
    return ModelListResponse(models=router_registry.list_models(llm_data_path))
```

### Task 4.2: `/api/v1/route` and `/api/v1/infer` endpoints

**Reuses:** `llmrouter.cli.router_inference.load_router`, `.route_query`, `.infer_query` directly
— these already contain 100% of the routing/inference logic (including the `--route-only` vs
full-inference distinction documented in `docs/architecture/inference_pipeline.md`); the endpoint
only adapts HTTP request/response shapes.

- [ ] **Step 1: Append to `backend/api/routers/management.py`**

```python
from backend.api.schemas.inference import InferRequest, InferResponse, RouteRequest, RouteResponse


@router.post("/route", response_model=RouteResponse)
async def route(request: RouteRequest):
    from llmrouter.cli.router_inference import load_router, route_query

    router_instance = load_router(request.router, request.config_path)
    result = route_query(request.query, router_instance, request.router)
    return RouteResponse(**result)


@router.post("/infer", response_model=InferResponse)
async def infer(request: InferRequest):
    from llmrouter.cli.router_inference import infer_query, load_router

    router_instance = load_router(request.router, request.config_path)
    result = infer_query(
        request.query,
        router_instance,
        request.router,
        max_tokens=request.max_tokens,
        temperature=request.temperature,
    )
    return InferResponse(**{k: v for k, v in result.items() if k in InferResponse.model_fields})
```

(Verify `infer_query`'s exact parameter names/order by reading `llmrouter/cli/router_inference.py`
lines 275+ before finalizing this call — adjust argument names here to match exactly; the plan's
job is to specify the wrapping pattern precisely, and the implementer must confirm the exact
signature against current source since it's read, not re-derived, at execution time.)

### Task 4.3: Benchmark orchestration service (per your refinement — two modes, offline scoring)

**Reuses:** `llmrouter.cli.router_inference.load_router` for construction, the router's own
`route_single()` for the routing decision, and the **existing, already-generated**
`routing_data_test` performance/latency/token-count columns (attached to every router instance via
`MetaRouter`'s `DataLoader`) for scoring — this avoids requiring live `API_KEYS` for benchmarking
(this sandboxed environment has none configured) while still reusing real evaluation data the
existing data-generation pipeline produced, rather than reimplementing evaluation.

- [ ] **Step 1: Write `backend/api/services/benchmark.py`**

```python
"""Benchmark orchestration service.

Evaluates a router by routing each query in its test set and looking up that
routed model's ALREADY-MEASURED performance/latency/token-usage for that
exact query from routing_data_test (generated by the existing
llmrouter/data pipeline) -- this is "offline" scoring: it reuses real,
previously-computed evaluation results rather than requiring a live API call
per query, matching this phase's requirement to build this as an
orchestration layer over existing evaluation data/logic, not a reimplementation.
"""
from collections import Counter
from typing import Dict, List, Optional

from backend.api.schemas.benchmark import BenchmarkResult


def _load_router_for_benchmark(router_name: str, config_path: str):
    from llmrouter.cli.router_inference import load_router

    return load_router(router_name, config_path)


def run_benchmark(
    router_name: str, config_path: str, dataset: str = "default", sample_size: Optional[int] = None
) -> BenchmarkResult:
    router_instance = _load_router_for_benchmark(router_name, config_path)

    test_df = getattr(router_instance, "routing_data_test", None)
    if test_df is None or len(test_df) == 0:
        raise ValueError(
            f"Router '{router_name}' has no routing_data_test loaded -- check its "
            f"config's data_path.routing_data_test."
        )

    if dataset != "default" and "task_name" in test_df.columns:
        test_df = test_df[test_df["task_name"] == dataset]

    queries = test_df["query"].unique().tolist()
    if sample_size:
        queries = queries[:sample_size]

    routing_counts: Counter = Counter()
    performances: List[float] = []
    latencies: List[float] = []
    token_counts: List[float] = []
    failures = 0

    for query in queries:
        try:
            result = router_instance.route_single({"query": query})
            model_name = result.get("model_name") or result.get("predicted_llm")
            routing_counts[model_name] += 1

            row = test_df[(test_df["query"] == query) & (test_df["model_name"] == model_name)]
            if len(row) == 0:
                failures += 1
                continue
            performances.append(float(row.iloc[0]["performance"]))
            if "response_time" in row.columns:
                latencies.append(float(row.iloc[0]["response_time"]))
            if "token_num" in row.columns:
                token_counts.append(float(row.iloc[0]["token_num"]))
        except Exception:
            failures += 1

    accuracy = sum(performances) / len(performances) if performances else 0.0
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
    avg_tokens = sum(token_counts) / len(token_counts) if token_counts else 0.0

    return BenchmarkResult(
        router=router_name,
        dataset=dataset,
        num_queries=len(queries),
        accuracy=accuracy,
        average_latency_seconds=avg_latency,
        average_token_usage=avg_tokens,
        routing_distribution=dict(routing_counts),
        failures=failures,
        evaluation_summary=(
            f"{len(performances)}/{len(queries)} queries scored via existing "
            f"routing_data_test performance values; {failures} failed/unmatched."
        ),
    )


def run_benchmark_compare(
    router_configs: Dict[str, str], dataset: str = "default", sample_size: Optional[int] = None
) -> List[BenchmarkResult]:
    results = [
        run_benchmark(name, config_path, dataset, sample_size)
        for name, config_path in router_configs.items()
    ]
    return sorted(results, key=lambda r: r.accuracy, reverse=True)
```

- [ ] **Step 2: Write a fast unit test using synthetic data** (mirrors Phase 2's lesson: test the
  smallest component, not a full live pipeline) — `tests/backend/test_benchmark_service.py`:

```python
import pandas as pd
import pytest

from backend.api.services.benchmark import run_benchmark


class _FakeRouter:
    def __init__(self, routing_data_test):
        self.routing_data_test = routing_data_test

    def route_single(self, query_input):
        # Deterministic fake: always route to "model_a"
        return {"model_name": "model_a"}


def test_run_benchmark_scores_against_existing_routing_data(monkeypatch):
    df = pd.DataFrame(
        [
            {"query": "q1", "model_name": "model_a", "performance": 1.0,
             "response_time": 0.5, "token_num": 100, "task_name": "default"},
            {"query": "q2", "model_name": "model_a", "performance": 0.0,
             "response_time": 0.3, "token_num": 80, "task_name": "default"},
        ]
    )
    fake_router = _FakeRouter(df)

    import backend.api.services.benchmark as benchmark_module
    monkeypatch.setattr(
        benchmark_module, "_load_router_for_benchmark", lambda name, cfg: fake_router
    )

    result = run_benchmark("fake_router", "unused_config.yaml")

    assert result.num_queries == 2
    assert result.accuracy == pytest.approx(0.5)
    assert result.routing_distribution == {"model_a": 2}
    assert result.failures == 0
```

- [ ] **Step 3: Run the test**

```bash
pytest tests/backend/test_benchmark_service.py -v
```

Expected: 1 passed. This validates the orchestration logic in isolation, without needing real
router construction, example data, or API keys — consistent with the fast/isolated testing
principle established in Phase 2.

### Task 4.4: `/api/v1/train`, `/api/v1/benchmark`, `/api/v1/benchmark/compare` (job-backed)

**Reuses:** `llmrouter.cli.router_train.train_router` for training;
`backend.api.services.benchmark.run_benchmark`/`run_benchmark_compare` from Task 4.3.

- [ ] **Step 1: Append to `backend/api/routers/management.py`**

```python
from fastapi import BackgroundTasks, HTTPException

from backend.api.schemas.benchmark import (
    BenchmarkCompareRequest,
    BenchmarkCompareResult,
    BenchmarkRequest,
    BenchmarkResponse,
)
from backend.api.schemas.jobs import JobListResponse, JobResponse
from backend.api.schemas.training import TrainAcceptedResponse, TrainRequest
from backend.api.services.jobs import get_job_manager


@router.post("/train", response_model=TrainAcceptedResponse, status_code=202)
async def train(request: TrainRequest, background_tasks: BackgroundTasks):
    from llmrouter.cli.router_train import train_router

    manager = get_job_manager()
    job = manager.submit("train", lambda: None)

    def _run():
        train_router(
            router_name=request.router,
            config_path=request.config_path,
            device=request.device,
            verbose=False,
        )
        return {"router": request.router, "config_path": request.config_path}

    background_tasks.add_task(manager.run, job.job_id, _run)
    return TrainAcceptedResponse(job_id=job.job_id)


@router.post("/benchmark", response_model=BenchmarkResponse, status_code=202)
async def benchmark(request: BenchmarkRequest, background_tasks: BackgroundTasks):
    from backend.api.services.benchmark import run_benchmark

    manager = get_job_manager()
    job = manager.submit("benchmark", lambda: None)

    def _run():
        return run_benchmark(
            request.router, request.config_path, request.dataset, request.sample_size
        ).model_dump()

    background_tasks.add_task(manager.run, job.job_id, _run)
    return BenchmarkResponse(job_id=job.job_id)


@router.post("/benchmark/compare", response_model=BenchmarkResponse, status_code=202)
async def benchmark_compare(request: BenchmarkCompareRequest, background_tasks: BackgroundTasks):
    from backend.api.services.benchmark import run_benchmark_compare

    manager = get_job_manager()
    job = manager.submit("benchmark_compare", lambda: None)

    def _run():
        results = run_benchmark_compare(
            request.config_paths, request.dataset, request.sample_size
        )
        return BenchmarkCompareResult(
            leaderboard=results, ranking=[r.router for r in results]
        ).model_dump()

    background_tasks.add_task(manager.run, job.job_id, _run)
    return BenchmarkResponse(job_id=job.job_id)


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str):
    manager = get_job_manager()
    job = manager.store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return JobResponse(**job.to_dict())


@router.get("/jobs", response_model=JobListResponse)
async def list_jobs(limit: int = 50):
    manager = get_job_manager()
    return JobListResponse(jobs=[JobResponse(**j.to_dict()) for j in manager.store.list(limit)])
```

### Task 4.5: `/api/v1/metrics` endpoint

**Reuses:** `scripts/repo_metrics.py`'s already-built, rerunnable metrics computation (Phase 1) —
this endpoint calls it rather than reimplementing repository introspection.

- [ ] **Step 1: Append to `backend/api/routers/management.py`**

```python
@router.get("/metrics")
async def metrics():
    """Repository/runtime metrics -- reuses scripts/repo_metrics.py's existing
    computation rather than reimplementing it."""
    import sys

    sys.path.insert(0, ".")  # repo_metrics.py is a script, not an installed package
    from scripts.repo_metrics import build_metrics

    return build_metrics()
```

(Check `scripts/repo_metrics.py`'s `build_metrics()` is importable as-is — it was written as a
script with a `main()` guard, so `build_metrics` itself should already be a plain importable
function; confirm during implementation and adjust the import path if `scripts/` isn't on the
Python path by default in the test/run environment.)

### Task 4.6: Wire the router into the app

- [ ] **Step 1: Update `backend/app.py`**

```python
# Replace the empty api_v1 = APIRouter(prefix="/api/v1") scaffold's usage:
from backend.api.routers.management import router as management_router

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(management_router)
app.include_router(api_v1)
```

- [ ] **Step 2: Full manual smoke test of every new endpoint**

```bash
source .venv/bin/activate
python -c "
from fastapi.testclient import TestClient
from backend.app import create_app
client = TestClient(create_app())

print('routers:', client.get('/api/v1/routers').status_code)
print('models:', client.get('/api/v1/models').status_code)
print('route:', client.post('/api/v1/route', json={
    'router': 'knnrouter',
    'config_path': 'configs/model_config_test/knnrouter.yaml',
    'query': 'test',
}).json())
print('benchmark:', client.post('/api/v1/benchmark', json={
    'router': 'knnrouter',
    'config_path': 'configs/model_config_test/knnrouter.yaml',
}).json())
"
```

Expected: `routers`/`models` return 200; `route` returns a routing decision (needs a trained
knnrouter model present — train one first via the CLI if `saved_models/knnrouter/` is empty);
`benchmark` returns `{"job_id": ..., "status": "queued"}` — then poll
`GET /api/v1/jobs/{job_id}` until `status == "completed"` and inspect `result`.

**Validation (Milestone 4):** Every endpoint in the user's minimum list responds correctly:
`/health`, `/api/v1/routers`, `/api/v1/models`, `/api/v1/route`, `/api/v1/infer`,
`/api/v1/train` (202 + job_id), `/api/v1/benchmark` (202 + job_id, job completes with a real
`BenchmarkResult`), `/api/v1/metrics`. Plus `/api/v1/jobs/{id}` and `/api/v1/jobs` (this phase's
required addition per your refinement). `git diff -- llmrouter/` shows zero changes (confirms
rule 8 — every endpoint calls existing code, none reimplements it).

- [ ] **Commit:** `git add backend/api/ && git commit -m "Add management REST endpoints: routers, models, route, infer, train, benchmark, jobs, metrics"`

---

## Milestone 5: Structured Logging

**Files:**
- Create: `backend/api/middleware/logging_context.py` (request-ID contextvar + structured
  formatter), `tests/backend/test_logging.py`
- Modify: `backend/app.py` (configure logging at startup)

- [ ] **Step 1: Write `backend/api/middleware/logging_context.py`**

```python
"""Structured logging: one JSON line per log record, with request ID,
execution time, router/model selected, and errors/warnings threaded through
via contextvars so nested calls (e.g. inside a background job) still log
with the originating request ID when available."""
import contextvars
import json
import logging
import time

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": time.time(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(log_level: str = "info") -> None:
    root = logging.getLogger()
    root.setLevel(log_level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    handler.addFilter(RequestContextFilter())
    root.handlers = [handler]
```

- [ ] **Step 2: Wire into `backend/app.py`**

```python
from backend.api.middleware.logging_context import configure_logging

def create_app(config: BackendConfig | None = None) -> FastAPI:
    config = config or BackendConfig.from_env()
    configure_logging(config.log_level)
    ...
```

- [ ] **Step 3: Write the test**

```python
# tests/backend/test_logging.py
import json
import logging

from backend.api.middleware.logging_context import (
    JSONFormatter,
    RequestContextFilter,
    request_id_var,
)


def test_json_formatter_includes_request_id():
    logger = logging.getLogger("test.logging")
    logger.addFilter(RequestContextFilter())
    formatter = JSONFormatter()

    token = request_id_var.set("abc-123")
    try:
        record = logger.makeRecord("test.logging", logging.INFO, __file__, 1, "hello", (), None)
        record = logging.LogRecord(
            name="test.logging", level=logging.INFO, pathname=__file__, lineno=1,
            msg="hello", args=(), exc_info=None,
        )
        RequestContextFilter().filter(record)
        formatted = json.loads(formatter.format(record))
    finally:
        request_id_var.reset(token)

    assert formatted["request_id"] == "abc-123"
    assert formatted["message"] == "hello"
    assert formatted["level"] == "INFO"
```

- [ ] **Step 4: Run the test**

```bash
pytest tests/backend/test_logging.py -v
```

Expected: 1 passed. (The full request-ID-per-HTTP-request wiring is completed in Milestone 7's
request-logging middleware, which sets `request_id_var` per request — this milestone builds the
logging infrastructure itself; Milestone 7 connects it to the request lifecycle.)

**Validation (Milestone 5):** Test passes; `configure_logging` runs without error when the app
starts (re-run Milestone 1's smoke test, confirm no exceptions).

- [ ] **Commit:** `git add backend/api/middleware/logging_context.py tests/backend/test_logging.py backend/app.py && git commit -m "Add structured JSON logging with request-ID context"`

---

## Milestone 6: Centralized Error Handling

**Files:**
- Create: `backend/api/exceptions/handlers.py`, `tests/backend/test_error_handling.py`
- Modify: `backend/app.py` (register the handlers)

- [ ] **Step 1: Write `backend/api/exceptions/handlers.py`**

```python
"""Centralized exception handlers -- every error response from /api/v1/*
uses the same ErrorResponse shape and never includes a raw traceback."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("backend.errors")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": str(exc.detail),
                "error_type": "http_error",
                "request_id": getattr(request.state, "request_id", None),
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": "Request validation failed",
                "error_type": "validation_error",
                "request_id": getattr(request.state, "request_id", None),
                "details": exc.errors(),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        # Log the full traceback server-side; never return it to the client.
        logger.error("Unhandled exception on %s: %s", request.url.path, exc, exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "error_type": "internal_error",
                "request_id": getattr(request.state, "request_id", None),
            },
        )
```

- [ ] **Step 2: Register in `backend/app.py`**

```python
from backend.api.exceptions.handlers import register_exception_handlers

def create_app(config: BackendConfig | None = None) -> FastAPI:
    ...
    app = FastAPI(...)
    register_exception_handlers(app)
    ...
```

- [ ] **Step 3: Write the test**

```python
# tests/backend/test_error_handling.py
from fastapi.testclient import TestClient

from backend.app import create_app


def test_404_returns_uniform_error_shape():
    client = TestClient(create_app())
    response = client.get("/api/v1/jobs/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error_type"] == "http_error"
    assert "error" in body


def test_validation_error_returns_422_with_details():
    client = TestClient(create_app())
    response = client.post("/api/v1/route", json={"router": "knnrouter"})  # missing required fields
    assert response.status_code == 422
    body = response.json()
    assert body["error_type"] == "validation_error"


def test_unhandled_exception_never_leaks_traceback():
    client = TestClient(create_app(), raise_server_exceptions=False)
    response = client.post(
        "/api/v1/route",
        json={"router": "nonexistent_router_xyz", "config_path": "bad.yaml", "query": "test"},
    )
    assert response.status_code in (404, 500)
    body = response.json()
    assert "Traceback" not in str(body)
    assert "File \"" not in str(body)
```

- [ ] **Step 4: Run the tests**

```bash
pytest tests/backend/test_error_handling.py -v
```

Expected: 3 passed.

**Validation (Milestone 6):** All 3 tests pass; manual check confirms no response body from any
endpoint ever contains the string `Traceback` or a file path stack frame.

- [ ] **Commit:** `git add backend/api/exceptions/ tests/backend/test_error_handling.py backend/app.py && git commit -m "Add centralized exception handlers with uniform error shape"`

---

## Milestone 7: Middleware

**Files:**
- Create: `backend/api/middleware/request_logging.py` (timing + request ID + structured log per
  request), `tests/backend/test_middleware.py`
- Modify: `backend/app.py` (add CORS, GZip, request-logging middleware; lifespan for graceful
  shutdown)

- [ ] **Step 1: Write `backend/api/middleware/request_logging.py`**

```python
"""Request-logging + timing middleware: assigns a request ID, times the
request, and logs router/model selected when present in the response body."""
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from backend.api.middleware.logging_context import request_id_var

logger = logging.getLogger("backend.requests")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())
        token = request_id_var.set(request_id)
        request.state.request_id = request_id
        start = time.time()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        elapsed = time.time() - start
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Execution-Time"] = f"{elapsed:.4f}"
        logger.info(
            "%s %s -> %s (%.4fs) [request_id=%s]",
            request.method, request.url.path, response.status_code, elapsed, request_id,
        )
        return response
```

- [ ] **Step 2: Wire middleware into `backend/app.py`** (order matters — CORS should wrap
  everything; the request-logging middleware should be innermost so its timing is accurate):

```python
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.api.middleware.request_logging import RequestLoggingMiddleware

def create_app(config: BackendConfig | None = None) -> FastAPI:
    ...
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # backend is not adding auth in Phase 3 (out of scope); revisit
                                # alongside auth in a future phase, not silently tightened here
        allow_methods=["*"],
        allow_headers=["*"],
    )
    ...
```

- [ ] **Step 3: Graceful shutdown via lifespan**

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.getLogger("backend.lifecycle").info("Backend starting up")
    yield
    logging.getLogger("backend.lifecycle").info("Backend shutting down")

# Pass lifespan=lifespan to the FastAPI(...) constructor call.
```

- [ ] **Step 4: Write the test**

```python
# tests/backend/test_middleware.py
from fastapi.testclient import TestClient

from backend.app import create_app


def test_response_has_request_id_and_timing_headers():
    client = TestClient(create_app())
    response = client.get("/health")
    assert "X-Request-ID" in response.headers
    assert "X-Execution-Time" in response.headers


def test_cors_headers_present_on_options_preflight():
    client = TestClient(create_app())
    response = client.options(
        "/api/v1/routers",
        headers={"Origin": "http://example.com", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code in (200, 204)
    assert "access-control-allow-origin" in {k.lower() for k in response.headers.keys()}
```

- [ ] **Step 5: Run the tests**

```bash
pytest tests/backend/test_middleware.py -v
```

Expected: 2 passed.

**Validation (Milestone 7):** Both tests pass. Manual check: response headers include
`X-Request-ID`/`X-Execution-Time` on every request; CORS preflight succeeds; app starts and stops
cleanly (lifespan logs both messages, confirmed by capturing stdout during a `TestClient` context
manager exit).

- [ ] **Commit:** `git add backend/api/middleware/ tests/backend/test_middleware.py backend/app.py && git commit -m "Add request logging, timing, CORS, compression, and graceful shutdown middleware"`

---

## Milestone 8: Docker

**Files:** Create `Dockerfile`, `docker-compose.yml`, `docker-compose.override.yml` (dev),
`.dockerignore`

- [ ] **Step 1: Write `.dockerignore`**

```
.venv/
__pycache__/
*.pyc
.git/
saved_models/
llmrouter/saved_models/
.pytest_cache/
docs/superpowers/
```

- [ ] **Step 2: Write `Dockerfile`** (multi-stage, base install only — matches Phase 0's confirmed
  working `pip install -e .` path; does not bake in the GPU-only `router-r1` extra):

```dockerfile
FROM python:3.10-slim AS base

WORKDIR /app

# System deps some base dependencies (torch, sentencepiece) need to build/run.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY llmrouter/ ./llmrouter/
COPY openclaw_router/ ./openclaw_router/
COPY backend/ ./backend/
COPY configs/ ./configs/
COPY custom_routers/ ./custom_routers/
COPY data/example_data/ ./data/example_data/

RUN pip install --no-cache-dir -e .

EXPOSE 8080

CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8080"]
```

- [ ] **Step 3: Write `docker-compose.yml`** (production-oriented base):

```yaml
services:
  backend:
    build: .
    image: llmrouter-backend:latest
    ports:
      - "8080:8080"
    environment:
      - BACKEND_HOST=0.0.0.0
      - BACKEND_PORT=8080
      - BACKEND_LOG_LEVEL=info
    volumes:
      - saved_models:/app/saved_models
    restart: unless-stopped

volumes:
  saved_models:
```

- [ ] **Step 4: Write `docker-compose.override.yml`** (dev overrides — live-reload, source mount;
  Compose automatically layers this over `docker-compose.yml` when present, so
  `docker compose up` alone gives the dev experience, matching "one-command startup"):

```yaml
services:
  backend:
    build:
      context: .
    volumes:
      - ./llmrouter:/app/llmrouter
      - ./backend:/app/backend
      - ./openclaw_router:/app/openclaw_router
      - ./configs:/app/configs
    environment:
      - BACKEND_LOG_LEVEL=debug
    command: ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8080", "--reload"]
```

- [ ] **Step 5: Real build-and-run validation (Docker confirmed available/running in this
  environment)**

```bash
docker compose build backend
docker compose up -d backend
sleep 5
curl -sf http://localhost:8080/health
curl -sf http://localhost:8080/api/v1/routers | head -c 300
docker compose logs backend | tail -30
docker compose down
```

Expected: build succeeds, `/health` and `/api/v1/routers` respond correctly from inside the
container, logs show structured JSON lines (Milestone 5's formatter), clean shutdown on `down`
(Milestone 7's lifespan messages visible in logs).

- [ ] **Step 6: Production-mode check** (no override file, explicit compose file only):

```bash
docker compose -f docker-compose.yml up -d backend
curl -sf http://localhost:8080/health
docker compose -f docker-compose.yml down
```

**Validation (Milestone 8):** Both dev (`docker compose up`) and prod
(`docker compose -f docker-compose.yml up`) modes build and serve real traffic successfully in
this environment (not just "the YAML looks right" — actually verified via `curl` against a
running container).

- [ ] **Commit:** `git add Dockerfile docker-compose.yml docker-compose.override.yml .dockerignore && git commit -m "Add Docker dev/prod environments with one-command startup"`

---

## Milestone 9: Testing

**Files:**
- Create: `tests/backend/test_openai_compat.py` (mounted openclaw_router still works),
  `tests/backend/test_openapi.py` (schema validation, every endpoint documented), enhance
  existing `tests/backend/*` files if coverage gaps found

### Task 9.1: Confirm the mounted OpenAI-compatible surface still works end to end

- [ ] **Step 1: Write `tests/backend/test_openai_compat.py`**

```python
from fastapi.testclient import TestClient

from backend.app import create_app


def test_openclaw_models_endpoint_reachable_through_backend():
    client = TestClient(create_app())
    response = client.get("/v1/models")
    assert response.status_code == 200
    assert response.json()["object"] == "list"


def test_openclaw_health_is_shadowed_by_backend_health():
    """Confirms the mount-order design: the backend's own /health wins, not
    openclaw_router's internal one, per backend/app.py's documented ordering."""
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.json() == {"status": "ok"}
```

### Task 9.2: OpenAPI schema and Swagger UI validation

- [ ] **Step 1: Write `tests/backend/test_openapi.py`**

```python
from fastapi.testclient import TestClient

from backend.app import create_app

EXPECTED_PATHS = [
    "/health",
    "/api/v1/routers",
    "/api/v1/models",
    "/api/v1/route",
    "/api/v1/infer",
    "/api/v1/train",
    "/api/v1/benchmark",
    "/api/v1/benchmark/compare",
    "/api/v1/jobs",
    "/api/v1/jobs/{job_id}",
    "/api/v1/metrics",
]


def test_openapi_schema_is_valid_and_covers_every_endpoint():
    client = TestClient(create_app())
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["openapi"].startswith("3.")
    for path in EXPECTED_PATHS:
        assert path in schema["paths"], f"Missing from OpenAPI schema: {path}"


def test_swagger_ui_serves_successfully():
    client = TestClient(create_app())
    response = client.get("/docs")
    assert response.status_code == 200
    assert "swagger" in response.text.lower()


def test_redoc_serves_successfully():
    client = TestClient(create_app())
    response = client.get("/redoc")
    assert response.status_code == 200
```

- [ ] **Step 2: Run the full backend test suite**

```bash
source .venv/bin/activate
pytest tests/backend/ -v
```

Expected: every test across all Milestone 2/5/6/7/9 files passes.

### Task 9.3: Full regression check against the rest of the repo

- [ ] **Step 1: Run the complete pre-existing suite alongside the new backend tests**

```bash
pytest tests/ -v
```

Expected: the Phase 2 baseline (51 passed, 10 skipped) plus all new `tests/backend/` tests passing,
0 failures.

- [ ] **Step 2: Confirm zero changes to `llmrouter/` and `openclaw_router/`**

```bash
git diff 4b003a3 --stat -- llmrouter/ openclaw_router/
```

Expected: empty output — proves rule 8 (endpoints call existing code) and the "openclaw_router
must not be rewritten" requirement held for the entire phase, not just Milestone 1.

**Validation (Milestone 9):** All of the above. Every endpoint in the user's minimum list has at
least one direct test; OpenAPI schema includes every path; Swagger UI and ReDoc both serve.

- [ ] **Commit:** `git add tests/backend/ && git commit -m "Add OpenAPI validation, OpenAI-compat mount tests, and full backend test suite"`

---

## Milestone 10: Documentation

**Files:**
- Create: `docs/api/README.md` (API overview, auth/versioning notes, endpoint reference),
  `docs/api/openapi_notes.md` (how to access `/docs`/`/redoc`/`/openapi.json`),
  `docs/backend/architecture.md` (backend structure, mount strategy, job system),
  `docs/backend/request_lifecycle.md` (Mermaid sequence diagrams: request flow, error flow, job
  lifecycle — per your refinement's explicit ask), `docs/deployment/docker.md` (build/run
  instructions for dev and prod)
- Modify: `docs/architecture/high_level.md` (add a pointer to the new backend, not a rewrite)

### Task 10.1: `docs/api/README.md`

- [ ] **Step 1: Write it**, covering: base URL, `/api/v1/*` vs `/v1/*` surfaces and why both exist
  (link to the migration doc), a table of every endpoint (method, path, purpose, reuses-which-
  existing-function), how to get an OpenAPI spec (`/openapi.json`), Swagger UI (`/docs`), ReDoc
  (`/redoc`).

### Task 10.2: `docs/backend/architecture.md`

- [ ] **Step 1: Write it**, covering: the `backend/` directory structure and each subpackage's
  responsibility, the mount-order dependency for `/health` (documented precisely, since it's a
  non-obvious but load-bearing detail), the Job/JobStore/JobManager design and why it's structured
  as a Protocol (Phase 4 swap-ability), the middleware stack and its order.

### Task 10.3: `docs/backend/request_lifecycle.md` — Mermaid diagrams

- [ ] **Step 1: Sequence diagram — synchronous request** (e.g. `POST /api/v1/route`): client →
  middleware (request ID assigned) → route handler → `llmrouter.cli.router_inference.load_router`/
  `route_query` → response → middleware (timing header) → client.

- [ ] **Step 2: Sequence diagram — background job** (e.g. `POST /api/v1/train`): client → handler
  → `JobManager.submit` (returns job immediately, 202) → `BackgroundTasks` schedules
  `JobManager.run` → `llmrouter.cli.router_train.train_router` executes → `JobStore.update` →
  client polls `GET /api/v1/jobs/{id}` → sees `completed`/`failed` + result/error.

- [ ] **Step 3: Sequence diagram — error flow**: client → handler raises/an exception occurs →
  centralized exception handler catches it → traceback logged server-side only → uniform
  `ErrorResponse` JSON returned to client.

### Task 10.4: `docs/deployment/docker.md`

- [ ] **Step 1: Write it**, covering: `docker compose up` (dev, live-reload), `docker compose -f
  docker-compose.yml up` (prod), environment variables (`BACKEND_HOST`/`PORT`/`LOG_LEVEL`/
  `OPENCLAW_CONFIG`), volumes (`saved_models` persistence — ties back to Phase 2's canonical
  model-path fix), and the exact `curl` commands used to validate the build in Milestone 8 (so a
  reader can reproduce that validation themselves).

### Task 10.5: Update `docs/architecture/high_level.md`

- [ ] **Step 1: Add a short new subsection** ("Phase 3: Production Backend") pointing to
  `docs/backend/architecture.md` and `docs/migration/phase2_to_phase3.md`, noting the backend
  composes `openclaw_router` rather than replacing it — a few sentences and links, not a rewrite
  of this existing doc.

**Validation (Milestone 10):** All 5 docs exist, no placeholders, every Mermaid diagram
syntactically reviewed (same manual-check method used successfully in Phase 1), every code
example in the docs actually matches what Milestones 1-9 built (spot-check 3 at random against
actual source).

- [ ] **Commit:** `git add docs/api/ docs/backend/ docs/deployment/ docs/architecture/high_level.md && git commit -m "Add API/backend/deployment documentation and request lifecycle diagrams"`

---

## Final Validation (Before Reporting Phase 3 Complete)

- [ ] Full regression suite passes: `pytest tests/ -v` — 0 failures, including all `tests/backend/`
  tests alongside the Phase 0/1/2 suite.
- [ ] `ruff check backend/` and `ruff format --check backend/` clean (new code, full formatting
  applied from the start, unlike Phase 2's "don't bulk-reformat pre-existing files" carve-out —
  everything in `backend/` is new this phase).
- [ ] `mypy --follow-imports=silent backend/` reviewed (lenient config from Phase 2 still applies).
- [ ] `git diff <phase-3-start-commit> --stat -- llmrouter/ openclaw_router/` empty — zero changes
  to the business layer or the existing OpenAI-compatible implementation.
- [ ] Docker dev and prod modes both build and serve real traffic (Milestone 8's validation
  re-run once at the end, not just once mid-phase).
- [ ] Every endpoint in the user's minimum list, plus `/api/v1/jobs*`, has a passing test and an
  OpenAPI schema entry.
- [ ] Documentation synchronized: Milestone 10 complete, spot-checked against actual source.

## Plan Self-Review

**Spec coverage:** Every one of the user's 10 original milestones, plus all 3 detailed refinements
(single backend hosting both API surfaces via mounting; benchmark as a two-mode orchestration
service with a persistence-ready `BenchmarkResult` schema; Job/JobStore/JobManager abstraction with
`GET /jobs/{id}` and `GET /jobs`) map to a concrete task above — see the coverage table at the top.

**Placeholder scan:** Every task specifies exact file paths, complete code (not sketches) for new
files, and exact validation commands. Two spots explicitly flag "verify exact signature against
current source before finalizing" (Task 4.2's `infer_query` call, Task 4.5's `build_metrics`
import) rather than guessing a signature this plan can't fully confirm without re-reading the
live file at execution time — this is the same "concrete investigation, not vague scope" pattern
used successfully in Phases 1 and 2, not a placeholder.

**Type/name consistency:** `JobManager`/`JobStore`/`Job`/`JobStatus` are used identically across
Milestone 2's definition, Milestone 4's usage, Milestone 9's tests, and Milestone 10's diagrams.
`BenchmarkResult`'s field names in the Milestone 3 schema match exactly what Milestone 4's
`benchmark.py` service constructs.

---

## Execution

Per your explicit instruction: **inline execution**, matching Phases 1 and 2. Proceeding
sequentially M0 → M10 upon approval, each milestone validated and committed before the next
begins, stopping after Phase 3 for approval before Phase 4.
