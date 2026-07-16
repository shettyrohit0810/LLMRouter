# Architecture Decisions

See `high_level.md` for the verification-marker legend. Every entry below synthesizes findings
already source-verified in Milestones 2-6; this document doesn't introduce new claims, it connects
existing ones and gives each a forward-looking recommendation.

### 1. Plugin-based router extensibility

**Decision:** Custom routers extend `MetaRouter` and are auto-discovered from `custom_routers/`,
`~/.llmrouter/plugins/`, or `$LLMROUTER_PLUGINS`, without modifying `llmrouter/`.

**Context/Tradeoff:** Stated explicitly in the plugin system's own docstring — see
`plugin_architecture.md`, "Why a Plugin System." Validation is intentionally shallow (`hasattr`
check on two method names), trading strictness for ease of extension.

**Constraints It Creates:** A malformed plugin fails silently unless `verbose=True` is passed
(never is, by default, at any CLI call site) — see `plugin_architecture.md`'s Limitations.

**Recommendation:** **Keep** the mechanism; **fix** the silent-failure default (surface the
underlying exception even when `verbose=False`, or at minimum log a one-line warning by default
rather than requiring debug mode).

### 2. Registry-based CLI dispatch with two divergent loading paths

**Decision:** `ROUTER_REGISTRY`/`ROUTER_TRAINER_REGISTRY` are plain dicts, populated from
hardcoded imports, `try/except`-guarded optional imports, and plugin discovery, in that order.

**Context/Tradeoff:** Simple and inspectable as a dict, but two of the 18 built-in routers
(`KNNMultiRoundRouter`, `LLMMultiRoundRouter`) are loaded via a path that bypasses
`llmrouter/models/__init__.py` entirely — see `plugin_architecture.md`'s "Known Gap."

**Constraints It Creates:** `from llmrouter.models import X` is not a reliable way to obtain every
built-in router — it works for 18 but not these 2 — and this specific inconsistency breaks
`pytest tests/` collection for their test files (Phase 0, re-confirmed structurally in
`router_pipeline.md`).

**Recommendation:** **Fix.** Route both multi-round routers through
`llmrouter/models/__init__.py` (guarded by `try/except` like the other optional routers), so there
is exactly one loading path for every built-in router. Low effort, no behavior change for the CLI
(which already works), fixes the import path and the test-collection breakage in one change.

### 3. YAML-driven configuration with three distinct path-resolution mechanisms

**Decision:** Every router's config is YAML with a common `data_path`/`model_path`/`hparam` shape.
Relative paths inside it are resolved against a computed "project root."

**Context/Tradeoff:** `configuration_system.md` traces this to three different, independently
implemented mechanisms — one correct and shared (`MetaRouter`'s `DataLoader`), one buggy and
duplicated across 11 trainers (off-by-one-shallow), and one correct-but-different (3 routers
compute it independently, including `TSRouter`'s deliberately-one-level-further variant for
locating a sibling repo).

**Constraints It Creates:** `save_model_path`/`load_model_path` resolve inconsistently with
`data_path` for 11 of 16 trainable routers — trained models silently land inside the installed
package directory rather than at the repo root a user would reasonably expect from a
`saved_models/...` relative path.

**Recommendation:** **Fix**, and this is the highest-value single fix identified across all of
Phase 1: consolidate all "project root" computation into one shared helper (e.g.
`llmrouter/utils/paths.py`) that every router/trainer imports rather than recomputing. This would
simultaneously fix all 11 affected trainers with one change, rather than 11 separate ones.

### 4. Train/test config-pair convention

**Decision:** Every trainable router has separate `configs/model_config_train/<router>.yaml` and
`configs/model_config_test/<router>.yaml` files rather than one config serving both purposes.

**Context/Tradeoff:** **[inference, per `configuration_system.md`]** Keeps `save_model_path`
(train-only) and `load_model_path` (test-only) from coexisting in a way that invites confusion
about which is active for a given invocation.

**Constraints It Creates:** None identified — this convention appears to work cleanly and wasn't
implicated in any bug found during Phase 1.

**Recommendation:** **Keep** as-is.

### 5. `try/except`-guarded optional imports for heavy/optional routers

**Decision:** `llmrouter/models/__init__.py` wraps 6 routers' imports (those needing
`torch-geometric`, gated HF models, or `vllm`) in `try/except Exception: X = None`.

**Context/Tradeoff:** Prevents one router's missing optional dependency from breaking `import
llmrouter` entirely for every other router — see `plugin_architecture.md`'s "try/except
Import-Guard Pattern." Costs debuggability: the original exception is discarded, so `X = None`
looks identical whether the dependency is missing, incompatible, or the module has a genuine bug.

**Constraints It Creates:** A developer debugging "why is `GraphRouter` unavailable" has no signal
from the guard itself — they must manually re-run the import outside the `try/except` to see the
real error.

**Recommendation:** **Revisit.** Keep the guard (the crash-prevention benefit is real and
important), but preserve the original exception (e.g. `except Exception as e: GraphRouter = None;
_GRAPH_IMPORT_ERROR = e`) so it can be surfaced on request rather than only via manual
re-investigation.

### 6. Non-pytest standalone test scripts

**Decision:** Only 8 of the ~37 files under `tests/` are pytest-collectible
(`docs/metrics/repository_metrics.md`'s Tests section); `tests/train_test/` and
`tests/inference_test/` (29 files, one per router) are `argparse`+`__main__` scripts, not pytest
tests.

**Context/Tradeoff:** **[inference]** These plausibly predate a formal test-suite decision and
were written as manual per-router verification scripts during development — each one runs a
single router's train or inference path standalone and prints human-readable success/failure,
which is a reasonable way to smoke-test a router while building it, but doesn't compose into an
automated regression suite.

**Constraints It Creates:** "Run all existing tests" (this contract's standing rule) cannot mean
`pytest tests/` for this repo as it stands — that command fails at collection (duplicate module
basenames across `train_test/`/`inference_test/`, no `__init__.py` in either — Phase 0 finding,
re-confirmed structurally in `router_pipeline.md`) even before considering decision #2's
`ImportError`. Every phase of this contract that needs to "run the tests" has had to work around
this by invoking scripts individually rather than via one `pytest` command.

**Recommendation:** **Long-term redesign candidate**, not urgent. Converting the 29 standalone
scripts into real pytest tests (with fixtures for the shared example-data setup) would let "run
all tests" mean one command again, and would give router-level regression coverage this repo
currently lacks entirely for anything beyond plugin discovery and the OpenClaw HTTP layer.

### 7. Two parallel OpenClaw server implementations

**Decision (or rather, apparent lack of one):** Both `llmrouter/serve/` and `openclaw_router/`
exist, implement the same OpenAI-compatible-server feature, and the CLI's `serve` subcommand wires
only to `openclaw_router/` — see `high_level.md`'s duplication writeup.

**Context/Tradeoff:** `openclaw_router/` is more complete (adds `media.py`, `memory.py`) and
correctly loads built-in routers via the canonical registry (runtime-verified this session).
`llmrouter/serve/` is smaller, still publicly documented via its own docstring
(`from llmrouter.serve import create_app, run_server`), and its `RouterAdapter` is
runtime-verified broken for every built-in router (silently falls back to random selection).

**Constraints It Creates:** Anyone following `llmrouter/serve/`'s own docstring instructions
rather than the CLI gets the broken implementation, with no warning that a better-maintained
alternative exists at `openclaw_router/`.

**Recommendation:** **Fix — second-highest-value finding from Phase 1 after decision #3.**
Either delete/deprecate `llmrouter/serve/` in favor of `openclaw_router/` (if it's genuinely
superseded, which the evidence strongly suggests), or, if there's an undiscovered reason both need
to exist, fix `RouterAdapter` to use the canonical registry like `openclaw_router/`'s
`LLMRouterAdapter` does, and document why two implementations are intentional.

## How to Use This Document

Each entry's Recommendation is a Phase 1 output for Phase 2 to act on, not a decision made during
Phase 1 itself — per this phase's constraints, nothing above has been implemented. See
`phase2_recommendations.md` for these same findings organized by priority/effort/risk rather than
by architectural topic.
