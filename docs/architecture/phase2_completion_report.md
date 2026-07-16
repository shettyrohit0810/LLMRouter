# Phase 2 Completion Report — Stabilization & Refactoring

**Phase:** 2 — Stabilization & Refactoring
**Branch:** `phase0/build-and-verify`
**Base:** Phase 1 tag `phase-1-architecture-complete` (commit `a99ff0d`)
**Date:** 2026-07-16

## Phase Summary

Phase 2 fixed every bug verified in Phase 1, reduced duplication Phase 1 identified, standardized
one genuine configuration inconsistency, measurably improved `list-routers`' startup performance,
added lint/format/type-check tooling, and converted the standalone verification scripts into a
real, categorized pytest suite — all without adding new product features, redesigning the
architecture, or breaking existing CLI behavior. Work proceeded through 7 milestones (M0-M6),
each validated and committed independently, following the approved implementation plan
(`docs/superpowers/plans/2026-07-16-phase2-stabilization-refactoring.md`).

## Git Commit History (Phase 2)

```
45d2c0d Fix 6 Phase 1-verified bugs and deprecate llmrouter/serve
38cfed3 Reorganize tests/ into unit/integration/regression with capability markers
9060f5a Deduplicate parse_size(); correct a Phase 1 refactoring recommendation
7684f5e Configuration consistency audit (Milestone 4)
a11053b Defer heavy transformers/litellm imports to fix list-routers performance
9a79b59 Add ruff (lint+format) and mypy (lenient) as dev tooling
```

(Plus this report's own commit, immediately following.)

## Bugs Fixed

Each fix below followed reproduce → write failing test → fix → validate → document, per this
phase's required workflow.

### 1. GMTRouter constructor bug

- **Root cause:** `GMTRouter.__init__` called `super().__init__(yaml_path=yaml_path)` without
  passing `model=`, but `MetaRouter.__init__` requires `model` as a non-defaulted positional
  argument, raising `TypeError` on every construction.
- **Files modified:** `llmrouter/models/gmtrouter/router.py`
- **Regression risk:** Low — isolated to one router's constructor.
- **Validation:** `tests/regression/test_gmtrouter_construction.py` (fails before fix with the
  exact `TypeError`, passes after); manual `llmrouter train --router gmtrouter ...` confirms
  construction now succeeds (training itself reaches a separate, unfixed, pre-existing
  data-availability gap — documented, not fixed, since it wasn't Phase-1-verified).

### 2. Trainer/router save-load path bug (11 routers) — root cause corrected during investigation

- **Root cause (as Phase 1 documented it):** 11 trainers independently recomputed "project_root"
  with one `dirname()` call too few, landing inside `llmrouter/saved_models/` instead of the
  repo-root `saved_models/`.
- **Root cause (as Phase 2 investigation actually found it):** the identical bug also
  independently existed in each of the 11 routers' own `router.py` (used to resolve
  `load_model_path` at inference time) — not just their `trainer.py` (save-path resolution) as
  Phase 1's audit scoped it. This was discovered when fixing only `trainer.py` caused inference to
  fail looking in the old, now-orphaned location. Per explicit instruction, both files were fixed
  together as one unit rather than stopping at the file boundary Phase 1 happened to have audited.
- **Files modified:** new `llmrouter/utils/paths.py`; both `router.py` and `trainer.py` in
  `knnrouter`, `svmrouter`, `mlprouter`, `mfrouter`, `elorouter`, `graphrouter`, `gmtrouter`,
  `hybrid_llm`, `causallm_router`, `personalizedrouter`, `knnmultiroundrouter` (22 files across 11
  routers).
- **Regression risk:** Medium — touches save/load paths for 11 of 16 trainable routers. Mitigated
  by a migration-based compatibility approach (per explicit instruction): saves always go to the
  canonical (repo-root) location; loads check canonical first, then fall back to the legacy
  location and auto-migrate (copy) with a `DeprecationWarning`, disableable via
  `LLMROUTER_DISABLE_LEGACY_MIGRATION=1`.
- **Validation:** `tests/unit/test_paths.py` (7 cases: new path only, legacy path only, both
  present, missing model, migration-once, disable-env-var, save-always-canonical). Manual
  end-to-end verification for 3 routers (knnrouter, mlprouter, elorouter) confirmed training saves
  to the canonical location and inference loads from it. Manual migration test confirmed a model
  planted at the legacy path is copied to canonical with a visible warning. **Note on warning
  visibility:** Python suppresses `DeprecationWarning` by default outside code running as literal
  `__main__` — `warnings.warn()` alone would have been invisible to a normal CLI user, so
  `resolve_model_path` also prints the message to stderr, verified via the real CLI (not just
  `pytest.warns()`, which captures warnings regardless of Python's default filter).

### 3. Duplicate multi-round router loading

- **Root cause:** `KNNMultiRoundRouter`/`LLMMultiRoundRouter` were never imported in
  `llmrouter/models/__init__.py`, so `from llmrouter.models import X` failed with `ImportError`
  even though the CLI worked (direct submodule import, bypassing `__init__.py`).
- **Files modified:** `llmrouter/models/__init__.py`
- **Regression risk:** Low — purely additive.
- **Validation:** `tests/regression/test_multiround_router_imports.py` (3 cases).

### 4. hybrid_llm configuration issue — root cause corrected during investigation

- **Root cause (as Phase 1 documented it):** shipped config's `hparam.large` referenced a model
  absent from the example routing data.
- **Root cause (as Phase 2 investigation actually found it):** there is no `hparam.large` YAML
  key. `_resolve_small_large()` (`hybrid_llm/router.py`) picks small/large dynamically by parsing
  `size` from the full `llm_data` candidate pool, with no check that the picked "large" candidate
  (`mixtral-8x22b-instruct-v0.1`, the largest by size) actually has recorded performance rows in
  `routing_data_train` — it doesn't, causing `pivot.dropna(subset=[small, large])` to raise
  `KeyError`.
- **Files modified:** `llmrouter/models/hybrid_llm/router.py` (not the YAML config, which does not
  contain the field originally suspected)
- **Regression risk:** Low — the fix filters candidates to those with recorded data, falling back
  to the unfiltered pool if that leaves fewer than 2 candidates (no behavior change for configs
  that don't hit this edge case).
- **Validation:** `tests/regression/test_hybrid_llm_config.py`; manual
  `llmrouter train --router hybrid_llm ...` confirms full training now completes (5616 samples,
  auto-selected large model `llama-3.3-nemotron-super-49b-v1`); `tests/integration/
  test_hybrid_llm.py` exercises train+infer end to end.

### 5. dcrouter dtype issue

- **Root cause:** `compute_similarity` (`dcmodel.py:82`) did `input1 @ input2.T` where `input1`
  (the backbone's hidden state) is `float16` and `input2` (the learnable per-LLM embedding table)
  is `float32`, raising `RuntimeError` on CPU.
- **Files modified:** `llmrouter/models/routerdc/dcmodel.py`
- **Regression risk:** Low — the fix (`torch.promote_types` before the matmul) is a minimal,
  targeted dtype alignment; promotes to the higher-precision dtype rather than truncating the
  trainable embeddings.
- **Validation:** Two-tier test design, refined three times during development per explicit
  guidance to keep tests properly isolated and CI-bounded:
  - **Primary (fast, deterministic unit test):** `tests/regression/
    test_dcrouter_dtype.py::test_compute_similarity_handles_mismatched_dtypes` calls
    `compute_similarity` directly with synthetic mismatched-dtype tensors (<1s).
  - **Lightweight integration test:** `test_dcrouter_trains_one_step_on_cpu_without_dtype_error`
    exercises the real `DCRouter`/`DCTrainer`/`RouterModule` pipeline, but with a tiny fake
    backbone (`_TinyFakeBackbone`) reproducing the exact fp16-hidden-state/fp32-embeddings
    condition without real transformer computation (~9s total for both tests).
  - **Isolation history** (documented in the test file, summarized here): an initial attempt
    running one real training step with the full backbone and dataset exceeded 10 minutes and was
    killed; profiling found `DCRouter` construction itself is fast (~3s) but the real DeBERTa
    backbone's forward/backward pass over 512-token padded sequences is expensive per batch
    regardless of step count or sample count. Truncating the dataset to 8-32 samples didn't fix
    this and separately broke the auxiliary cluster-contrastive loss term (needs multiple distinct
    clusters per batch — a real, separately-documented precondition of that loss term, unrelated
    to the dtype bug, not itself a bug). The fake-backbone substitution was the change that
    actually isolated the behavior under test.
  - The full real-backbone, full-dataset workflow remains available as a manual/benchmark check
    (`llmrouter train --router dcrouter --config configs/model_config_train/dcrouter.yaml`) but is
    intentionally not a required CI regression test given its multi-minute CPU cost.

### 6. llmrouter/serve controlled deprecation

- **Root cause / finding:** Two parallel OpenAI-compatible server implementations exist;
  `llmrouter/serve/`'s `RouterAdapter` only loads routers from `custom_routers/*` and silently
  falls back to random selection for any of the 18 built-in routers, while `openclaw_router/`'s
  `LLMRouterAdapter` (which the `llmrouter serve` CLI command actually uses) correctly uses the
  canonical registry.
- **Files modified:** `llmrouter/serve/__init__.py`, `llmrouter/serve/server.py` (docstring); new
  `docs/architecture/decisions/0001-openclaw-server-deprecation.md`
- **Regression risk:** Low — adds a `DeprecationWarning`, doesn't change either server's actual
  behavior (deliberately not deleted or rewritten, per explicit instruction, to preserve backward
  compatibility for any external code importing `llmrouter.serve` directly).
- **Validation:** `tests/regression/test_serve_deprecation.py` (3 cases: `openclaw_router` still
  loads built-in routers correctly; `llmrouter.serve.create_app`/`run_server` both emit the
  warning). The ADR documents why it's retained temporarily, what's canonical, and the Phase 3+
  removal plan.

## Refactorings

1. **`parse_size()` deduplication.** Identical implementation existed in `smallest_llm/router.py`
   and `largest_llm/router.py`. Moved to `llmrouter/utils/model_size.py`; both routers, and
   `hybrid_llm`'s existing `from llmrouter.models.largest_llm import parse_size` import, resolve
   through it without any call-site changes elsewhere. Characterization test (12 cases) confirms
   identical behavior before and after.

2. **Plugin registry merge logic — investigated, NOT applied.** The originally planned refactor
   (replace `router_inference.py`'s and `router_train.py`'s inline plugin-merge loops with
   `PluginRegistry.register_to_dict()`) was found, on investigation, to be a real behavior change
   in disguise: `register_to_dict()`'s bare-class-vs-tuple semantics match neither consumer.
   `ROUTER_REGISTRY` always wants a bare class; `ROUTER_TRAINER_REGISTRY` wants a tuple only when
   a trainer exists and otherwise routes to a different dict (`UNSUPPORTED_ROUTERS`) entirely.
   Phase 1's characterization of this as "pure DRY cleanup, no behavior change" was corrected in
   `docs/architecture/plugin_architecture.md`. Characterization tests
   (`tests/unit/test_plugin_registry_merge.py`) lock down the current, correct, per-consumer
   behavior instead of changing it.

## Configuration Cleanup

Audited config loading (which routers parse YAML independently of `MetaRouter`'s shared
`yaml.safe_load` — 4 found, all deliberate for data-before-model construction order, not
inconsistent), key-access patterns (bracket vs. `.get()` — mixed but reflects legitimate
required-vs-optional semantics, not a bug), and trainer constructor defaults (found and fixed one
real inconsistency: `CausalLMTrainer` defaulted `device="cuda"` while every other trainer defaults
`"cpu"`/`None` — fixed, locked down by `tests/unit/test_trainer_device_defaults.py`). The rest of
the audit concluded the current state is already reasonably consistent; documented rather than
manufacturing changes.

## Performance Improvements

`python -X importtime` profiling corrected Phase 1's imprecise diagnosis: the `list-routers` cost
wasn't "importing every router class" broadly, but three specific module-level imports of
`transformers`/`litellm` (in `llmrouter/utils/embeddings.py`, `llmrouter/utils/api_calling.py`,
`llmrouter/models/automix/data_pipeline.py`) that ran regardless of which router was requested.
Each was deferred into the function that actually uses it (already-lazy-init functions in every
case — only the import itself needed deferring).

| Operation | Phase 1 baseline | Phase 2 (after fix) | Change |
|---|---|---|---|
| `llmrouter --help` | 0.04s | 0.04s | unchanged (expected) |
| `llmrouter list-routers` | 6.44s | **4.71s** | **~27% faster** |

Regression-guarded by `tests/unit/test_list_routers_performance.py` (generous 15s bound).

## Test Coverage Improvements

**Before (Phase 1):** 8 of ~37 files under `tests/` were pytest-collectible at all; `pytest
tests/` failed outright at collection (duplicate module basenames across `train_test/`/
`inference_test/`, no `__init__.py` in either).

**After (Phase 2):** `pytest tests/` runs the entire suite as a single command — **51 passed, 10
skipped, 0 failed** (up from 8 passed / N/A collection). Test suite reorganized into
`tests/{unit,integration,regression}/` with 8 capability markers
(`unit/integration/regression/gpu/external_api/gated_model/external_repository/manual`) registered
in `pyproject.toml`. 10 routers converted from standalone scripts to real `tests/integration/`
pytest tests (5 classical-ML routers, graphrouter, smallest_llm, largest_llm, randomrouter,
hybrid_llm); every blocked or not-yet-exercised router (9 of them, plus `test_websocket.py`'s
live-server dependency) gets an explicit `pytest.skip()` with its exact reason — nothing silently
omitted. Full breakdown in `docs/testing/test_matrix.md`.

Two issues were discovered and fixed as part of this milestone specifically because they were
blocking "`pytest tests/` works as one command" (this milestone's actual goal, not scope creep):
`configs/model_config_test/hybrid_llm.yaml` missing a required `hparam` key (routed around in the
test rather than editing the example config), and `tests/test_websocket.py`'s async test becoming
a hard failure (rather than an absence) once collection was fixed — marked skip with a clear
reason.

## Remaining Technical Debt

- **`llmrouter/serve/`'s `RouterAdapter` bug itself is unchanged** — deprecated, not fixed or
  deleted. Removal plan in the ADR targets Phase 3+.
- **`llmrouter/models/__init__.py`'s `try/except` guards still discard the original exception**
  for 6 optional routers (recommendation #9, not in Phase 2's approved scope).
- **`personalizedrouter`, `llmmultiroundrouter`/`knnmultiroundrouter`'s full behavior, and
  `router_r1`** remain without integration test coverage (imports fixed/tested for the multi-round
  routers; full train/infer behavior is not).
- **`custom_routers/thresholdrouter/config.yaml`** is still missing (README's own example
  references it).
- **GMTRouter's separate, unfixed issues discovered during Phase 2**: `router.py`'s
  `_load_pretrained_model` uses a CWD-relative (not project-root-relative) checkpoint path — a
  different mechanism than the Phase-1-verified `project_root` bug, not fixed since it wasn't
  Phase-1-verified; and the example environment has no `data/mt_bench/training_set.jsonl`, so
  training doesn't complete even though construction now succeeds.
- **README doesn't document external prerequisites** (gated HF models, TSRouter sibling repo, GPU
  requirement for `router_r1`) — these are documented in the architecture docs and test skip
  reasons, but not in the project's actual README.
- **33 pre-existing files this phase lightly touched** (e.g. adding one import line to a
  `router.py`) still carry pre-existing lint debt (pervasive `E501`/`W293`/`F401` found by `ruff
  check`, not introduced by Phase 2) — deliberately not bulk-reformatted this phase to avoid
  diff noise unrelated to the actual fixes; candidate for a dedicated formatting-only phase.
- **`llmrouter/utils/api_calling.py` has 53 pre-existing mypy errors** (type mismatches unrelated
  to anything Phase 2 changed there beyond one deferred-import line) — out of scope, not fixed.

## Documentation Corrections Made This Phase

Per explicit instruction to correct documentation whenever investigation shows the originally
documented root cause was incorrect, rather than preserving the original assumption:

1. **`router_pipeline.md`'s hybrid_llm entry** — corrected from "config/data mismatch" to the
   actual mechanism (`_resolve_small_large()`'s missing data-availability check). Original Phase 1
   entry preserved below the correction as historical record, explicitly marked as superseded.
2. **`configuration_system.md`'s Mechanism 2 section** — extended from "11 trainers" to the full,
   corrected scope (22 files: both `router.py` and `trainer.py` in all 11 routers), discovered when
   fixing only the save side broke the load side.
3. **`router_pipeline.md`'s dcrouter entry** — corrected the config filename
   (`dcrouter.yaml`, not `routerdc.yaml` as Phase 1 stated) and added the separately-discovered
   cluster-loss-needs-diversity constraint.
4. **`plugin_architecture.md`'s Future Refactoring Opportunities** — corrected the
   `register_to_dict()` recommendation from "pure DRY cleanup, no behavior change" to an explicit
   explanation of why it would actually be a behavior change, with a code comment added to
   `register_to_dict()` itself warning future readers.
5. **`class_relationships.md`'s GMTRouter example, `high_level.md`'s serve duplication section,
   `router_pipeline.md`'s gmtrouter/knnmultiroundrouter/llmmultiroundrouter entries** — updated to
   reflect fixed status while preserving the original bug description as historical/educational
   record (append-don't-delete, consistent with Phase 1's own documentation practice).
6. **`performance_baseline.md`** — added the Phase 2 update section with corrected diagnosis and
   measured before/after.
7. **`phase2_recommendations.md`** — every one of the 13 Phase 1 recommendations marked with its
   Phase 2 disposition (fixed / addressed differently / deferred), so the record of what Phase 1
   *thought* needed fixing and what Phase 2 *actually* found and did are both preserved and
   distinguishable.

## Phase 3 Recommendations

See `phase2_recommendations.md`'s updated disposition list for full detail. Highest-value
remaining items, in priority order:

1. **Fix `llmrouter/serve/`'s `RouterAdapter` or delete it** (per the ADR's removal plan) — the
   controlled deprecation from Phase 2 is a stopgap, not a resolution.
2. **Deep-dive `llmmultiroundrouter`** (691/672 LOC file/class, largest in the repo, still the
   least-understood router relative to its size) and `personalizedrouter`.
3. **Preserve the discarded exception in the optional-router `try/except` guards** — small,
   low-risk, improves debuggability.
4. **Add the missing `custom_routers/thresholdrouter/config.yaml`.**
5. **Document external prerequisites in the actual README** (gated models, TSRouter sibling repo,
   GPU requirement) — currently only in architecture docs and test skip reasons.
6. **Fix GMTRouter's `_load_pretrained_model` CWD-relative path** and provide/document
   `data/mt_bench/training_set.jsonl` so training can complete past construction.
7. **Consider a dedicated formatting-only pass** over the 33 files Phase 2 lightly touched (and
   the wider codebase) now that `ruff` is configured — the tooling is in place; a full-codebase
   pass was explicitly out of Phase 2's scope.

## Validation Summary

- **Full regression suite:** `pytest tests/` — 51 passed, 10 skipped, 0 failed (~2m17s).
- **No existing functionality regressed:** manual re-check of the exact Milestone 0 baseline
  commands (`list-routers`, `train --router knnrouter`, `infer --router knnrouter --route-only`)
  shows identical behavior, with the intended path-resolution fix (model now saves to/loads from
  the canonical `saved_models/` at repo root instead of `llmrouter/saved_models/`).
- **Performance measurements updated:** `docs/architecture/performance_baseline.md`'s Phase 2
  section, side by side with Phase 1's original numbers.
- **Documentation synchronized:** 7 corrections listed above, made throughout Milestones 1-6 as
  they were discovered, not batched at the end.
- **All fixes tested:** every Milestone 1 bug fix has a dedicated regression test; every Milestone
  3 refactor has a characterization test.
- **Git history:** 6 commits, one per milestone (M0 had nothing to commit), each with a
  descriptive message; no squashing.

## Phase 2 Status

**Complete.** Per the standing contract and this phase's explicit instructions: **Phase 3 does
not begin automatically.** Awaiting approval.
