# Component Diagram

See `high_level.md` for the verification-marker legend (`[source]`/`[runtime]`/`[inference]`).

## Module Dependency Diagram

Derived from grepping cross-subpackage `from llmrouter.X import` / `import llmrouter.X` statements
across every `.py` file in each subpackage [source: targeted `grep -rhoE` pass over
`llmrouter/{cli,models,data,evaluation,prompts,serve,utils}` during this session], not from the
code-review-graph's query tools — those returned `not_found` for known symbols like `MetaRouter`
in this session (see `dependency_graph.md`'s tooling note) and were unreliable enough here that
this diagram is grep/read-verified instead.

```mermaid
graph TD
    CLI["llmrouter.cli"] --> Models["llmrouter.models"]
    CLI --> Utils["llmrouter.utils"]
    Models --> Data["llmrouter.data"]
    Models --> Utils
    Data --> Utils
    Evaluation["llmrouter.evaluation"] --> Utils
    Utils --> Prompts["llmrouter.prompts"]
    OpenClaw["openclaw_router"] --> CLI
    LegacyServe["llmrouter.serve (unused by CLI)"] --> CustomRouters["custom_routers"]
    CLI --> CustomRouters
    Plugins["llmrouter.plugin_system"]
```

`llmrouter.plugin_system` is drawn with no outgoing edges because it imports no `llmrouter.*`
module — it's a generic, dependency-free dynamic-import utility
[source: `llmrouter/plugin_system.py:22-27`, only `os`/`sys`/`importlib.util`/`pathlib`/`typing`/
`inspect` imported]. `llmrouter.serve` is drawn separately from `openclaw_router` because, despite
both implementing "the OpenClaw server," they are not the same code and the CLI only wires to
`openclaw_router` — see `high_level.md`'s duplication note.

## Per-Directory Breakdown

### `llmrouter/cli/`

- **Purpose:** Argparse-based command dispatch for the `llmrouter` console script.
- **Main Classes:** None of significance — this is a functions-and-argparse module, not a
  class-oriented one [source: `router_main.py`, `router_train.py`, `router_inference.py`,
  `router_chat.py` — no `class` definitions found relevant to dispatch logic].
- **Dependencies:** `llmrouter.models` (via `llmrouter.cli.router_inference.ROUTER_REGISTRY` and
  `llmrouter.cli.router_train.ROUTER_TRAINER_REGISTRY`), `llmrouter.utils`, `openclaw_router` (for
  `serve`), `custom_routers`/plugin system (indirectly, via the registries).
- **Entry Points:** `llmrouter` console script → `llmrouter.cli.router_main:main`
  [source: `pyproject.toml:65`].
- **Responsibilities:** Argument parsing, subcommand dispatch, top-level error-to-JSON formatting
  for `infer` (see `inference_pipeline.md`).
- **Future Refactoring Opportunities:** `router_main.py` is not in the metrics' largest-modules
  list, but `router_chat.py` (1066 LOC) and `router_inference.py` (703 LOC) are the 2nd and 7th
  largest files in the repo [source: `docs/metrics/repository_metrics.md`] — both are candidates
  for splitting argument-parsing from execution logic.

### `llmrouter/models/`

- **Purpose:** Every routing algorithm, one subpackage per algorithm, plus the two base classes
  (`meta_router.py`, `base_trainer.py`) everything else extends.
- **Main Classes:** `MetaRouter`, `BaseTrainer` (base classes); 18 concrete `XRouter`/`XTrainer`
  pairs — full list and per-router detail in `router_pipeline.md`.
- **Dependencies:** `llmrouter.data` (via `DataLoader`, used inside `MetaRouter.__init__` — see
  `configuration_system.md`), `llmrouter.utils`.
- **Entry Points:** Not directly executable; instantiated by the CLI's registries or by direct
  `from llmrouter.models import XRouter` imports (subject to the export gap documented in
  `plugin_architecture.md`).
- **Responsibilities:** Encapsulate one routing algorithm's train/inference logic behind the shared
  `MetaRouter`/`BaseTrainer` interface.
- **Future Refactoring Opportunities:** `llmrouter/models/__init__.py`'s inconsistent export list
  (two routers not exported, several wrapped in bare `try/except Exception` — see
  `plugin_architecture.md`) is the single highest-value cleanup target in this directory.

### `llmrouter/data/`

- **Purpose:** The offline data-generation pipeline (see `data_generation_pipeline.md`) plus
  runtime data loading used by `MetaRouter.__init__` (`DataLoader` class,
  `llmrouter/data/data_loader.py`).
- **Main Classes:** `DataLoader` [source: imported as `from llmrouter.data import DataLoader` in
  `llmrouter/models/meta_router.py:8`].
- **Dependencies:** `llmrouter.utils` (specifically `utils.data_processing`, `utils.evaluation`).
- **Entry Points:** `python llmrouter/data/data_generation.py --config ...`,
  `generate_llm_embeddings.py`, `api_calling_evaluation.py` — all directly executable per the
  README's 3-step pipeline usage.
- **Responsibilities:** Two distinct jobs live in this one directory: (1) offline dataset
  generation scripts, (2) the `DataLoader` class every router's `__init__` calls at runtime to
  attach training/test data to `self`. **[inference]** These are grouped together because they
  both produce/consume the same JSONL/embedding file formats, not because they share a runtime
  relationship — `data_generation.py` and friends are never imported by `DataLoader`.
- **Future Refactoring Opportunities:** Splitting the offline pipeline scripts from the runtime
  `DataLoader` into separate subpackages (e.g. `llmrouter/data_pipeline/` vs. `llmrouter/loading/`)
  would make the directory's dual purpose explicit rather than implicit.

### `llmrouter/evaluation/`

- **Purpose:** Metric registration and batch evaluation for routing outputs.
- **Main Classes:** See `evaluation_pipeline.md` for the registry mechanism traced from
  `batch_evaluator.py`/`example.py`.
- **Dependencies:** `llmrouter.utils.evaluation`.
- **Entry Points:** Used internally by the data pipeline's step 3 (API calling & evaluation), not
  directly CLI-exposed.
- **Responsibilities:** Score a router's/model's response against ground truth per task-specific
  metric.
- **Future Refactoring Opportunities:** None identified beyond what's already covered by
  `evaluation_pipeline.md`.

### `llmrouter/prompts/`

- **Purpose:** Prompt templates organized by category (`agentic_role/`, `data_prompts/`,
  `router_prompts/`, `task_prompts/`) [source: `ls llmrouter/prompts`].
- **Main Classes:** None — YAML/text templates plus loader functions consumed by
  `llmrouter.utils.prompting`.
- **Dependencies:** None outbound (leaf directory); consumed by `llmrouter.utils`.
- **Entry Points:** None — library-internal resource directory.
- **Responsibilities:** Centralize prompt text so task/router code doesn't hardcode strings.
- **Future Refactoring Opportunities:** None identified.

### `llmrouter/serve/` and `openclaw_router/`

Documented together because they implement the same feature twice — see `high_level.md`'s
duplication section for the full, runtime-verified writeup. Summary table:

| | `llmrouter/serve/` | `openclaw_router/` |
|---|---|---|
| **Purpose** | OpenAI-compatible server (per its own docstring) | OpenAI-compatible server, OpenClaw integration |
| **Main Classes** | `RouterAdapter` (buggy — see below) | `LLMRouterAdapter`, `OpenClawRouter` |
| **Dependencies** | `custom_routers.*` only | `llmrouter.cli.router_inference.ROUTER_REGISTRY` |
| **Entry Points** | `from llmrouter.serve import create_app, run_server` (public per docstring) | `llmrouter serve` CLI command (actually wired) |
| **Responsibilities** | Same feature, smaller/older implementation | Same feature, full-featured (adds `media.py` multimodal, `memory.py` routing memory) |
| **Verified defect** | `RouterAdapter._load_router` only checks `custom_routers.<name>.router`; requesting any of the 18 built-in routers (e.g. `knnrouter`) silently falls back to random selection with only a console warning [runtime-verified this session] | None found; correctly loads built-in routers via the canonical registry [runtime-verified this session] |
| **Future Refactoring Opportunity** | Deprecate/remove, or clearly document its purpose if intentional | — |

### `llmrouter/utils/`

- **Purpose:** Shared utilities: API calling (`api_calling.py`), embeddings (`embeddings.py`),
  data conversion/processing, evaluation helpers, prompting, tensor utilities, progress reporting,
  and more [source: 17 files, `ls llmrouter/utils`].
- **Main Classes:** Mostly function modules; no dominant class.
- **Dependencies:** `llmrouter.prompts`.
- **Entry Points:** None — internal library only.
- **Responsibilities:** Cross-cutting concerns every other subpackage needs (this is the most
  broadly-imported subpackage per the grep pass — imported by `cli`, `models`, `data`,
  `evaluation`).
- **Future Refactoring Opportunities:** At 17 files with no sub-grouping, this is the largest flat
  directory in the package; grouping into `utils/data/`, `utils/api/`, `utils/text/` would clarify
  responsibility boundaries as it grows, though **[inference]** its current flat structure hasn't
  caused a specific documented problem — this is a proactive suggestion, not a reaction to an
  observed defect.

### `custom_routers/`

- **Purpose:** Example plugin routers (`randomrouter/`, `thresholdrouter/`) demonstrating the
  plugin system, and the location any user's own custom routers are expected to live per the
  README's "Plugin Discovery" section.
- **Main Classes:** `RandomRouter`, `ThresholdRouter` — both extend `MetaRouter` per the README's
  own documented pattern.
- **Dependencies:** `llmrouter.models.meta_router.MetaRouter`.
- **Entry Points:** Discovered dynamically by `llmrouter.plugin_system` (see
  `plugin_architecture.md`) and by `openclaw_router`'s `LLMRouterAdapter` as a fallback config
  location.
- **Responsibilities:** Working, minimal examples of the plugin contract.
- **Future Refactoring Opportunities:** None identified.

### `custom_tasks/`

- **Purpose:** Example custom task/metric registration (`@register_prompt`, `@evaluation_metric`),
  mirroring `custom_routers/` for the task/evaluation side.
- **Main Classes:** None — decorator-registered functions.
- **Dependencies:** `llmrouter.utils.prompting`, `llmrouter.evaluation`.
- **Entry Points:** `import custom_tasks.my_tasks` (README's documented pattern) to trigger
  registration side-effects.
- **Responsibilities:** Demonstrate the task-extension mechanism.
- **Future Refactoring Opportunities:** None identified.

### `openclaw_router/`

Covered above alongside `llmrouter/serve/`.

### `ComfyUI/`

- **Purpose:** Custom nodes for the optional ComfyUI visual pipeline builder (`nodes.py`, 855 LOC —
  4th largest module in the repo).
- **Main Classes:** ComfyUI node classes (not investigated line-by-line in Phase 1 — flagged as
  **out of deep-dive scope** since it's an optional, separately-installed integration; the README
  documents it needs a separate ComfyUI installation with a symlink).
- **Dependencies:** **[inference, not deeply traced]** likely `llmrouter.models`/`llmrouter.data`
  for the actual pipeline nodes, based on the README's node categories ("Select Datasets", "Select
  LLMs", KNN/SVM/MLP router nodes), but this wasn't confirmed via source read in Phase 1 given the
  time budget — noted as a gap rather than guessed as fact.
- **Entry Points:** Loaded by an external ComfyUI installation via a symlink into its
  `custom_nodes/` directory (README's documented setup).
- **Responsibilities:** Visual/node-based alternative to the CLI.
- **Future Refactoring Opportunities:** Not assessed — recommend a dedicated deep-dive if ComfyUI
  becomes a priority surface in a later phase.

### `scripts/`

- **Purpose:** Operational shell scripts (`start-openclaw.sh`, `stop-openclaw.sh`,
  `print_session_tokens.sh`) plus this phase's new `repo_metrics.py`.
- **Main Classes:** None.
- **Dependencies:** `start-openclaw.sh` wraps the `openclaw_router` server per the README.
- **Entry Points:** Run directly by a human operator.
- **Responsibilities:** Operational convenience wrappers.
- **Future Refactoring Opportunities:** None identified.

### `configs/`

- **Purpose:** YAML configuration files — `model_config_train/` and `model_config_test/`, one pair
  per built-in router, plus `openclaw_example.yaml`.
- **Main Classes:** N/A (data, not code).
- **Dependencies:** N/A.
- **Entry Points:** Passed via `--config` to every CLI subcommand.
- **Responsibilities:** See `configuration_system.md` for the full schema and path-resolution
  writeup.
- **Future Refactoring Opportunities:** None identified beyond what `configuration_system.md`
  covers.

### `notebooks/`

- **Purpose:** One folder per router with paired training + inference `.ipynb` walkthroughs.
- **Main Classes:** N/A.
- **Dependencies:** Same as the CLI (imports `llmrouter.models` directly).
- **Entry Points:** Opened interactively via Jupyter; not part of any automated pipeline.
- **Responsibilities:** Tutorial/onboarding material.
- **Future Refactoring Opportunities:** None identified — not deeply audited in Phase 1 (out of
  scope: notebooks aren't "architecture" in the structural sense, and auditing 20 notebooks'
  content wasn't in the Phase 1 deliverable list).
