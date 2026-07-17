# High-Level Architecture

**Verification key used throughout this doc and its siblings:** `[source: path:line]` = confirmed
by reading the cited code. `[runtime: cmd]` = confirmed by executing the cited command in this
Phase 1 session. `[inference]` = reasoning not stated anywhere in the repo; this is the documenter's
best explanation, not an established fact.

## Purpose

LLMRouter is a pip-installable library (`llmrouter-lib`, `pyproject.toml:6-11`) plus a CLI
(`llmrouter` entrypoint, `pyproject.toml:64-65`) for training and running models that decide,
per query, which of several candidate LLMs should answer it — "routing" in the sense of picking
a model, not networking. It ships 18 built-in routing algorithms
[source: `llmrouter/models/`, cross-checked against `docs/metrics/repository_metrics.md`'s router
count], a data-generation pipeline for producing training data from benchmark datasets
(`llmrouter/data/`), and two separate OpenAI-compatible server implementations for deploying a
trained router in production (`llmrouter/serve/` and `openclaw_router/` — see §"A Duplication
Worth Knowing About" below).

## Why This Architecture

**[inference]** The project is organized as an installable library + CLI + plugin system, rather
than a single script or a hosted web service, because its primary audience is researchers and
practitioners who want to (a) compare many routing algorithms against their own data, and
(b) contribute new algorithms without touching the core codebase. Two pieces of direct evidence
support this: the README states the plugin system's explicit goal is to let users "add custom
router implementations without modifying the core codebase," and the repo ships 18 algorithms
side-by-side with a uniform CLI (`llmrouter train --router X`, `llmrouter infer --router X`) rather
than one blessed default — consistent with a benchmarking/research tool, not a single-purpose
production service.

## Major Subsystems

- **CLI** (`llmrouter/cli/`) — argparse-based entrypoint exposing `train`, `infer`, `chat`,
  `list-routers`, `version`, `serve` [runtime: `llmrouter --help`]. Thin dispatch layer: each
  subcommand's logic lives in its own module (`router_train.py`, `router_inference.py`,
  `router_chat.py`) and `router_main.py` just wires argparse to them
  [source: `llmrouter/cli/router_main.py:26,52,149,266`].
- **Models / Routers** (`llmrouter/models/`) — one subpackage per routing algorithm, each
  implementing a shared `MetaRouter`/`BaseTrainer` contract (see `class_relationships.md`). This
  is the intellectual core of the project — 18 packages, several (`graphrouter`, `gmtrouter`,
  `personalizedrouter`, `tsrouter`) using GNNs via `torch-geometric`, others using classical ML
  (`knnrouter`, `svmrouter`) or LLM-based reasoning (`llmmultiroundrouter`).
- **Data Pipeline** (`llmrouter/data/`) — the 3-step process (query extraction → LLM embedding
  generation → API-calling/evaluation) that turns benchmark datasets into the JSONL/embedding
  files routers train on. See `data_generation_pipeline.md`.
- **Evaluation** (`llmrouter/evaluation/`) — a decorator-based metric registry
  (`@evaluation_metric`) used by the data pipeline and by custom tasks. See
  `evaluation_pipeline.md`.
- **Plugin System** (`llmrouter/plugin_system.py`) — a generic, dependency-free (it imports no
  `llmrouter.*` modules itself [source: grep confirms only stdlib imports at
  `llmrouter/plugin_system.py:22-27`]) dynamic-import mechanism that lets `custom_routers/` and
  `custom_tasks/` extend the CLI's registry without editing `llmrouter/`. See
  `plugin_architecture.md`.
- **Serving** — see the dedicated subsection below; this one subsystem has an architectural
  wrinkle worth its own explanation.

## A Duplication Worth Knowing About: Two OpenClaw Server Implementations

**[source + runtime, verified this session]** The repo contains two separate implementations of
an OpenAI-compatible "OpenClaw Router" server:

1. **`openclaw_router/`** (top-level directory, 6 modules including `routers.py`, `media.py`,
   `memory.py`) — this is what `llmrouter serve` actually runs:
   `llmrouter/cli/router_main.py:266` does `from openclaw_router import run_server, create_app,
   OpenClawConfig`. Its router-loading class, `LLMRouterAdapter` (`openclaw_router/routers.py:250`),
   correctly resolves built-in routers through the canonical registry
   (`from llmrouter.cli.router_inference import ROUTER_REGISTRY, load_router`,
   `openclaw_router/routers.py:333`). **Runtime-verified**: instantiating
   `LLMRouterAdapter('knnrouter')` in this session correctly loaded the real `KNNRouter`, its
   trained pickle, and returned a real routed model name.
2. **`llmrouter/serve/`** (inside the installed package, 3 modules) — a second, smaller
   implementation with its own docstring advertising itself as a public API
   (`"""... Or via code: from llmrouter.serve import create_app, run_server"""`,
   `llmrouter/serve/server.py:9-11`). Its router-loading class, `RouterAdapter`
   (`llmrouter/serve/server.py:59`), **only** ever imports from `custom_routers.<name>.router`
   (`llmrouter/serve/server.py:76-86`) — it never references `llmrouter.models` or the CLI's
   registry at all. **Runtime-verified this session**: instantiating `RouterAdapter('knnrouter',
   'configs/model_config_test/knnrouter.yaml')` printed `[WARN] Failed to load router 'knnrouter':
   No module named 'custom_routers.knnrouter'` and silently fell back to random selection.

**[inference]** This looks like `llmrouter/serve/` predates `openclaw_router/` and was superseded
by it (the README's "Full Guide" link for OpenClaw points at `openclaw_router/README.md`, not
`llmrouter/serve/`). **Addressed in Phase 2** via a controlled deprecation (not deletion, to
preserve backward compatibility): `llmrouter.serve.create_app`/`run_server` now emit a
`DeprecationWarning` pointing to `openclaw_router` on every call, and
`docs/architecture/decisions/0001-openclaw-server-deprecation.md` records why the deprecated
implementation is retained for now, what's canonical, and the removal plan. The underlying
`RouterAdapter` bug itself is unchanged (still only loads `custom_routers/*`) — Phase 2's fix is
the warning/documentation, not a behavior change to the deprecated module, per this phase's
backward-compatibility constraint.

## Phase 3 Addition: Production Backend

As of Phase 3, a `backend/` package hosts a single FastAPI application (`backend/app.py`) that
serves two API surfaces from one process/port: a new management API (`/api/v1/*`, wrapping the
CLI's own functions — `load_router`, `route_query`, `infer_query`, `train_router` — rather than
reimplementing them) and the existing `openclaw_router` OpenAI-compatible API (`/v1/*`), mounted
unmodified via `app.mount()`. This does not change anything described above — the CLI, the 18
routers, the plugin system, and both OpenClaw implementations are exactly as documented in this
file; `backend/` is a new consumer sitting on top, not a replacement. Full detail: `docs/backend/architecture.md` (structure and rationale), `docs/backend/request_lifecycle.md`
(sequence diagrams), `docs/api/README.md` (endpoint reference), `docs/deployment/docker.md`
(containerization).

## How Subsystems Relate

See `component_diagram.md` for the full per-directory breakdown and a Mermaid diagram of the
import edges. In one sentence: CLI depends on Models and Utils; Models depend on Data and Utils;
Data depends on Utils; Evaluation depends on Utils; Utils depends on Prompts; the Plugin System is
a dependency-free leaf that CLI and (indirectly) Models consume; and Serving (`openclaw_router/`)
depends on the CLI's router registry, while its unused sibling (`llmrouter/serve/`) depends on
nothing but `custom_routers/`.

## Design Tradeoffs

- **Uniform CLI over 18 heterogeneous algorithms** trades algorithm-specific ergonomics for
  consistency — every router is invoked the same way, but this forces every router to conform to
  one `MetaRouter`/`BaseTrainer` contract even when an algorithm (e.g. Elo rating, which isn't
  really a trainable model in the PyTorch sense) doesn't naturally fit an `nn.Module` shape.
- **Plugin system as a parallel, undocumented-in-code loading path** (see
  `plugin_architecture.md`'s "Known Gap") trades flexibility for consistency — it's what lets
  `custom_routers/` work without touching `llmrouter/`, but it's also (partially) why the two
  multi-round routers ended up with two divergent, inconsistent loading paths.

## Limitations

- No `requirements-dev.txt` or test extra — the only way to know `pytest` is needed to run
  `tests/test_plugin_system.py` is to try it and get an import error [confirmed in Phase 0].
- Two parallel OpenClaw implementations (above) is a maintenance and correctness liability: a
  bug fixed in one won't be fixed in the other, and a new contributor has no signal about which one
  is "real" without reading `router_main.py`'s import statement.

## Future Refactoring Opportunities

- Deprecate or delete `llmrouter/serve/` in favor of `openclaw_router/`, or explicitly document why
  both exist if there's a reason not captured in this repo.
- Formalize the plugin-vs-package-registry loading paths into one mechanism (see
  `plugin_architecture.md`).
