# Migration Guide: Phase 3 → Phase 4

**Status:** Phase 4 in progress. Written before any Phase 4 implementation (Milestone 0's explicit
requirement) — describes the target architecture Milestones 1–14 build toward. No code changes in
this document.

## Current Architecture (End of Phase 3)

Per `docs/backend/architecture.md`:

- **`backend/`** — a single FastAPI application (`backend/app.py::create_app`) hosting two
  surfaces: `/api/v1/*` (management) and `/v1/*` (mounted, unmodified `openclaw_router`).
- **No persistence.** Every request is stateless except for the in-memory `JobStore`
  (`backend/api/services/jobs.py`), which is a process-local `Dict[str, Job]` — lost on restart,
  not shared across instances.
- **No authentication.** Every `/api/v1/*` and `/v1/*` route is unauthenticated; CORS is
  permissive (`allow_origins=["*"]`).
- **No multi-tenancy.** There is no concept of a user, organization, or project — one deployment
  serves one anonymous caller.
- **No caching layer, no rate limiting.**
- **Structured JSON logging** with a request-scoped `contextvars.ContextVar`, but no metrics
  export (Prometheus) or distributed tracing (OpenTelemetry).
- **CLI-driven configuration** — router/model config comes from YAML files on disk
  (`configs/model_config_*/*.yaml`, `configs/openclaw_example.yaml`), not a database.
- **No web UI** — Swagger (`/docs`) and ReDoc (`/redoc`) are the only interactive surfaces.

This is intentionally a *foundation*, not a finished product — Phase 3's own completion report
listed authentication, persistence, and rate limiting as the top Phase 4 recommendations.

## Target Architecture (End of Phase 4)

Still a **modular monolith** — one FastAPI process, one deployable. No Kubernetes, no
microservices, no service split. New capabilities are added as new modules inside `backend/`,
talking to two new backing services (PostgreSQL, Redis) that did not exist in Phase 3.

```mermaid
graph TD
    Dash["Next.js Dashboard\n(M13, separate deployable, REST-only client)"]
    Users["API Clients / SDKs"]

    Dash -->|"HTTPS, /api/v1/*"| App
    Users -->|"HTTPS, /api/v1/*, /v1/*"| App

    subgraph App["FastAPI Application (backend/, one process)"]
        MW["Middleware: CORS, GZip, Request Logging,\nAuth (JWT / API Key), Rate Limiting"]
        Mgmt["Management API /api/v1/*\n(routing, training, benchmark, jobs, metrics,\n+ new: auth, orgs, projects, experiments,\nregistry, analytics, audit-logs)"]
        OpenAI["OpenAI-Compatible API /v1/*\n(openclaw_router, still mounted, unchanged)"]
        RBAC["RBAC dependency\n(Owner/Admin/Developer/Viewer)"]
        Repos["Repository layer\n(SQLAlchemy, one repo class per aggregate)"]
    end

    MW --> Mgmt
    MW --> OpenAI
    Mgmt --> RBAC
    Mgmt --> Repos
    Mgmt --> Core["LLMRouter Core\n(llmrouter/*, unchanged)"]
    OpenAI --> Core

    Repos --> PG[("PostgreSQL\n(users, orgs, projects, jobs,\nexperiments, registry, audit, usage)")]
    MW --> Redis[("Redis\n(cache, rate limits, sessions)")]
    Mgmt --> Redis

    App -.->|"OTel traces + Prometheus metrics"| Observability["Observability stack (M12)"]
```

**What does not change:** `llmrouter/` and `openclaw_router/` remain untouched, exactly as in
Phase 3. `backend/api/routers/management.py`'s existing handlers keep calling the same
`load_router`/`route_query`/`infer_query`/`train_router` functions — Phase 4 adds a persistence
and auth layer *around* those calls (recording jobs/experiments, checking permissions, applying
rate limits), it does not change what they do.

**Why PostgreSQL, not the file-based `JobStore` pattern extended further.** Phase 3's `JobStore`
`Protocol` was designed specifically so a real backing store could replace `InMemoryJobStore`
without changing any client-visible API (`docs/backend/architecture.md`, "Async Job System").
Phase 4 exercises that seam: a `PostgresJobStore` implements the same `Protocol`, and the
`JobManager`/endpoint code in `management.py` does not change.

**Why Redis in addition to PostgreSQL, not instead of it.** Redis holds data that is
short-lived, high-write-volume, and doesn't need durability guarantees (rate-limit counters,
session/token blocklists, embedding/prediction caches) — using PostgreSQL for these would be
correct but slower and would add write pressure to the system of record. PostgreSQL holds
everything that must survive a restart and be queried relationally (users, orgs, jobs,
experiments, audit trail).

## Database Schema

All tables use a UUID primary key (`id`) unless noted. All tables get `created_at`; tables that
are mutated after creation also get `updated_at`. Managed entirely through Alembic migrations
(Milestone 1 creates the initial migration; every later milestone that adds/changes a table adds
its own migration — no hand-edited schema).

```mermaid
erDiagram
    USERS ||--o{ OAUTH_ACCOUNTS : has
    USERS ||--o{ REFRESH_TOKENS : has
    USERS ||--o{ ORGANIZATION_MEMBERS : "member of"
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : has
    ORGANIZATIONS ||--o{ PROJECTS : has
    PROJECTS ||--o{ API_KEYS : has
    PROJECTS ||--o{ JOBS : has
    PROJECTS ||--o{ EXPERIMENTS : has
    PROJECTS ||--o{ ROUTER_VERSIONS : has
    JOBS ||--o| TRAINING_JOB_DETAILS : "1:1 when job_type=train"
    JOBS ||--o| BENCHMARK_RESULTS : "1:1 when job_type=benchmark"
    JOBS ||--o{ EXPERIMENTS : "0:1 originates"
    ROUTERS ||--o{ ROUTER_VERSIONS : has
    ROUTER_VERSIONS ||--o| JOBS : "trained by"
    ORGANIZATIONS ||--o{ AUDIT_LOGS : has
    ORGANIZATIONS ||--o{ USAGE_RECORDS : has

    USERS {
        uuid id PK
        string email UK
        string hashed_password "nullable, OAuth-only users have none"
        string full_name
        bool is_active
        bool is_email_verified
        timestamp last_login_at
        timestamp created_at
    }
    OAUTH_ACCOUNTS {
        uuid id PK
        uuid user_id FK
        string provider "google | github"
        string provider_account_id
        timestamp created_at
    }
    REFRESH_TOKENS {
        uuid id PK
        uuid user_id FK
        string token_hash "hash only, never raw"
        timestamp expires_at
        bool revoked
        timestamp created_at
    }
    ORGANIZATIONS {
        uuid id PK
        string name
        string slug UK
        string plan "free | developer | enterprise"
        timestamp created_at
    }
    ORGANIZATION_MEMBERS {
        uuid id PK
        uuid organization_id FK
        uuid user_id FK
        string role "owner | admin | developer | viewer"
        timestamp created_at
    }
    PROJECTS {
        uuid id PK
        uuid organization_id FK
        string name
        string slug
        timestamp created_at
    }
    API_KEYS {
        uuid id PK
        uuid project_id FK
        string name
        string key_prefix "shown in UI, e.g. lr_live_ab12"
        string key_hash "sha256 of full key, never stored plaintext"
        uuid created_by FK
        timestamp last_used_at
        timestamp expires_at "nullable"
        bool revoked
        timestamp created_at
    }
    JOBS {
        uuid id PK
        uuid project_id FK
        string job_type "train | benchmark | benchmark_compare"
        string status "queued|running|completed|failed|cancelled"
        int progress "nullable, 0-100"
        jsonb result
        text error
        jsonb logs "append-only log lines"
        int retry_count
        uuid created_by FK "nullable"
        timestamp created_at
        timestamp started_at
        timestamp completed_at
    }
    TRAINING_JOB_DETAILS {
        uuid id PK
        uuid job_id FK
        string router_name
        string config_path
        string device
        string router_version_id FK "nullable, filled on completion"
    }
    BENCHMARK_RESULTS {
        uuid id PK
        uuid job_id FK
        string router
        string dataset
        int num_queries
        float accuracy
        float average_latency_seconds
        float average_token_usage
        jsonb routing_distribution
        int failures
        text evaluation_summary
    }
    EXPERIMENTS {
        uuid id PK
        uuid project_id FK
        uuid job_id FK "nullable"
        string experiment_type "train|benchmark|benchmark_compare|infer"
        string router_name
        string router_version
        string model_version
        jsonb metrics
        jsonb metadata
        float cost_estimate
        float duration_seconds
        uuid created_by FK
        timestamp created_at
    }
    ROUTERS {
        uuid id PK
        string name UK
        string class_name
        bool trainable
        string status "active | deprecated | unsupported"
        jsonb tags
        timestamp created_at
    }
    ROUTER_VERSIONS {
        uuid id PK
        uuid router_id FK
        uuid project_id FK "nullable, org-shared if null"
        string version_label
        string checkpoint_path
        uuid training_job_id FK "nullable"
        jsonb metadata
        string status "active | archived"
        timestamp created_at
    }
    MODELS {
        uuid id PK
        string name UK
        string provider
        text description
        int context_limit
        float input_price
        float output_price
        jsonb tags
        timestamp created_at
    }
    AUDIT_LOGS {
        uuid id PK
        uuid organization_id FK "nullable"
        uuid project_id FK "nullable"
        uuid user_id FK "nullable"
        uuid api_key_id FK "nullable"
        string action "e.g. auth.login, job.train.start, apikey.create"
        string resource_type
        string resource_id
        jsonb metadata
        string ip_address
        timestamp created_at
    }
    USAGE_RECORDS {
        uuid id PK
        uuid organization_id FK
        uuid project_id FK
        uuid api_key_id FK "nullable"
        uuid user_id FK "nullable"
        string endpoint
        string router_name "nullable"
        string model_name "nullable"
        float latency_ms
        int tokens_input "nullable"
        int tokens_output "nullable"
        float cost_estimate "nullable"
        int status_code
        timestamp created_at
    }
```

**Why `jobs` stays generic and `training_job_details`/`benchmark_results` are separate tables.**
The existing `Job` dataclass (Phase 3) is already generic across `train`/`benchmark`/
`benchmark_compare` — it doesn't know what it's running, only its lifecycle. Keeping that
contract at the database level (one `jobs` table, one `JobStore` implementation) means
`JobManager` still doesn't need to know about routers or benchmarks. `training_job_details` and
`benchmark_results` hold the domain-specific fields Milestone 4 needs to query/aggregate that
don't belong on the generic envelope — mirroring the same separation of concerns as
`backend/api/services/benchmark.py` (orchestration) vs. `backend/api/services/jobs.py` (generic
execution) in Phase 3.

## Authentication Model

Two independent client types authenticate differently, both terminating in the same
`get_current_principal` FastAPI dependency used by every protected route:

1. **Human users (dashboard, interactive API use)** — email+password or OAuth (Google/GitHub),
   issued a short-lived **JWT access token** (≈15 min) and a longer-lived **refresh token**
   (≈30 days, stored hashed in `refresh_tokens`, rotated on use). Access tokens are stateless
   (verified by signature, not a DB lookup) so they impose no per-request DB cost; refresh tokens
   are checked against the DB specifically so they can be revoked (logout, password reset,
   suspected compromise).
2. **Programmatic/API clients** — an **API key** (`lr_live_<random>` format), scoped to exactly
   one project. The full key is shown once at creation time and never stored — only
   `sha256(key)` and a short `key_prefix` (for display/identification) are persisted. Every
   request presenting an API key looks up by hash, checks `revoked`/`expires_at`, and updates
   `last_used_at`.

**Password hashing:** `passlib`'s `bcrypt` scheme (industry-standard, self-salting, adjustable
work factor) — never a custom hash.

**OAuth (Google, GitHub):** standard authorization-code flow. On callback, the backend exchanges
the code for the provider's profile (email, provider account ID), links or creates a `User` +
`OAuthAccount` row, and issues the same JWT/refresh-token pair as password login — OAuth users are
otherwise indistinguishable from password users to the rest of the system.

**Password reset:** time-limited, single-use signed token (same JWT-signing infrastructure, short
TTL, a dedicated `purpose: password_reset` claim so a leaked reset token can't be replayed as a
login token) emailed to the user.

**Email verification:** **stub only** in Phase 4, per the approved spec — the interface
(`EmailSender` protocol + a `ConsoleEmailSender` implementation that logs instead of sending) is
built so a real provider (SES, Postmark, etc.) can be swapped in later without changing the
verification flow's calling code.

**Session management:** "session" here means the refresh-token lifecycle above, not
server-side session state — no server-side session store is needed beyond the `refresh_tokens`
table, keeping the backend itself stateless between requests (any instance can validate any
access token).

## User Model

A `User` is a person, not scoped to any organization by itself — a `User` becomes a member of one
or more `Organization`s via `OrganizationMember` rows, each carrying its own `role`. This lets one
person belong to multiple organizations with different roles in each (e.g. Owner of their own org,
Viewer on a client's), which is standard SaaS multi-tenancy shape and matches "Organizations,
Users" being listed as separate top-level entities in the spec rather than users nesting inside
one organization.

## Organization Model

`Organization` is the billing/plan boundary (`plan: free | developer | enterprise`, consumed by
Milestone 6's rate-limit plan tiers). `Project` is the operational boundary underneath it — API
keys, jobs, experiments, and router versions all belong to a `Project`, not directly to an
`Organization`, so a single organization can isolate different workloads (e.g. "staging" vs
"production" projects) with separate API keys and separate job/experiment history while still
rolling up to one plan and one set of members for billing and access control.

## Job Persistence

Phase 3's `JobStore` `Protocol` (`create`/`get`/`update`/`list`) is implemented against
PostgreSQL instead of an in-memory dict. Every field already on the `Job` dataclass maps directly
to a `jobs` table column; two additions land only in the database model, not the API response
shape (backward compatible): `logs` (append-only array of log lines, so a job's execution can be
inspected after the process that ran it exits) and `retry_count` (incremented if a job is
resubmitted after failure — no automatic retry logic is added in Phase 4, just the counter and the
column, so Phase 5 can add a retry policy without another migration). `GET /api/v1/jobs/{id}` and
`GET /api/v1/jobs` keep their exact Phase 3 response shape; the only observable change is that job
history now survives a server restart.

## Experiment Persistence

An `Experiment` is a record that gets created *in addition to* a `Job` (or standalone, for
synchronous `/route`/`/infer` calls that never create a `Job`) — it is the queryable, structured
history view (router/model versions, metrics, cost, duration) that Phase 3's completion report
flagged as a Phase 4 candidate specifically because `BenchmarkResult` was already kept flat and
JSON-serializable for this. `Experiment` creation is opt-in per request (a `create_experiment:
bool` field on the relevant request schemas, defaulting to `true` for `train`/`benchmark`/
`benchmark_compare`, `false` for `infer` since inference is comparatively high-volume/low-value to
record individually — that default can be overridden per request), not mandatory, so existing
Phase 3 API clients that don't care about experiment tracking see no required changes.

## API Changes

All additions are new routes under `/api/v1/*`; no Phase 3 route's request or response schema
changes in a breaking way.

- **New:** `/api/v1/auth/*` (register, login, refresh, logout, password-reset request/confirm,
  oauth/google, oauth/github), `/api/v1/orgs/*`, `/api/v1/projects/*`, `/api/v1/api-keys/*`,
  `/api/v1/experiments/*`, `/api/v1/registry/*` (routers/versions/models), `/api/v1/analytics/*`,
  `/api/v1/audit-logs/*`.
- **Additive, backward-compatible:** `/api/v1/route`, `/api/v1/infer`, `/api/v1/train`,
  `/api/v1/benchmark`, `/api/v1/benchmark/compare` gain an *optional* authenticated identity
  (JWT or API key) which, when present, scopes the resulting job/experiment/usage record to a
  project and is used for rate limiting; when absent, these endpoints behave exactly as they did
  in Phase 3 (anonymous, unscoped, no persistence beyond the job itself) — see Migration Strategy
  below for why authentication starts optional rather than mandatory.
- **New response fields, not new required request fields:** `JobResponse` gains an optional
  `experiment_id` (populated when a linked `Experiment` was created); no Phase 3 client parsing
  `JobResponse` breaks by ignoring an unknown field.
- **`/health` gains dependency checks** for PostgreSQL and Redis connectivity, still returning
  `{"status": "ok"}` shape but now `503` (not `200`) if a required backing service is unreachable
  — a behavior change from Phase 3's unconditional `200`, called out explicitly since it affects
  container orchestration health checks (`docker-compose.yml`'s existing healthcheck continues to
  work, now checking something real).

## Migration Strategy

1. **Milestone 1** stands up PostgreSQL/SQLAlchemy/Alembic and the repository layer with **zero
   behavior change** — no endpoint reads or writes the database yet. This is the same
   "infrastructure before behavior" ordering Phase 3 used for the FastAPI skeleton itself.
2. **Authentication is additive and optional** through Milestones 2–6: existing Phase 3 endpoints
   keep working unauthenticated. This is a deliberate choice, not an oversight — Phase 4's spec
   requires "the REST API must remain the only public interface" and every new feature to ship
   with tests/docs/migrations *incrementally*; flipping existing endpoints to mandatory auth in
   one milestone would be a breaking change requiring its own deprecation window, which is out of
   scope for a single phase that's also introducing the auth system those endpoints would depend
   on. Making auth mandatory for the Phase 3 surface is an explicit Phase 5 candidate once real
   clients exist to coordinate a breaking change with.
3. **Every schema change ships as its own Alembic migration**, one per milestone that touches the
   schema (M1 initial tables, M4 remaining domain tables, later milestones' additive columns) —
   never a hand-edited schema, per Rule 9. Each migration includes a tested `downgrade()` (rollback
   notes live alongside each migration's own module docstring, per Rule 5).
4. **The in-memory `JobStore` is not deleted until its replacement is verified equivalent**
   (Milestone 7): same `Protocol`, same test suite re-run against the new implementation, plus new
   tests specifically for restart-survival, before `InMemoryJobStore` is removed from
   `get_job_manager()`'s default wiring. It can remain in the codebase as the implementation used
   by fast unit tests that don't need a real database.
5. **The Next.js dashboard (Milestone 13) is a separate deployable** (its own `package.json`,
   likely under `dashboard/`) that talks to the backend exclusively through `/api/v1/*` — it is a
   client of the REST API, not a new backend surface, keeping Rule 7 ("REST API must remain the
   only public interface") satisfied by construction.
6. **Rollback path at any milestone:** because every schema change is its own migration and every
   new route is additive, rolling back one milestone means `alembic downgrade -1` plus reverting
   that milestone's commit — no cross-milestone schema coupling is introduced (e.g. Milestone 8's
   `experiments` table does not alter Milestone 4's `jobs` table).
