# Phase 2 Recommendations

Every item below traces to a specific finding already documented in a Milestone 2-8 doc (linked by
filename) — nothing here is a new claim introduced at report-writing time. Effort is S(mall,
under an hour) / M(edium, a focused session) / L(arge, multi-session); Risk is the chance a fix
introduces a regression elsewhere; Impact is what fixing it buys.

## Immediate Fixes

Small, low-risk, high-confidence — each has a root cause traced to an exact source line.

1. **Fix `GMTRouter.__init__` missing `model=`** (`class_relationships.md`,
   `router_pipeline.md`'s gmtrouter entry). Pass the underlying `GMTRouterModel` (already imported
   at `gmtrouter/router.py:21`) as `model=` to `super().__init__()`, matching every other router's
   pattern. **Effort: S. Risk: low (isolated, one router). Impact: unblocks gmtrouter entirely —
   currently unusable.**

2. **Fix `hybrid_llm`'s example config/data mismatch** (`router_pipeline.md`'s hybrid_llm entry).
   Either change `configs/model_config_train/hybrid_llm.yaml`'s `hparam.large` to a model actually
   present in `data/example_data/routing_data/default_routing_train_data.jsonl`, or regenerate the
   example data to include `mixtral-8x22b-instruct-v0.1`. **Effort: S. Risk: low. Impact: unblocks
   the shipped example for this router.**

3. **Add the missing export for `KNNMultiRoundRouter`/`LLMMultiRoundRouter`**
   (`plugin_architecture.md`'s "Known Gap"). Add both to `llmrouter/models/__init__.py`'s import
   list (guarded by `try/except` like the other optional routers, for consistency). **Effort: S.
   Risk: low. Impact: fixes `from llmrouter.models import X` for these 2 routers and unblocks
   `pytest tests/` collection for their test files.**

4. **Add missing `__init__.py` to `tests/train_test/` and `tests/inference_test/`**
   (`architecture_decisions.md` decision #6, Phase 0 finding). Resolves the module-basename
   collision that currently breaks `pytest tests/` collection even before considering #3.
   **Effort: S. Risk: low. Impact: `pytest tests/` becomes runnable as one command instead of
   requiring per-file invocation.**

5. **Add the missing `custom_routers/thresholdrouter/config.yaml`** (`router_pipeline.md`'s
   thresholdrouter entry) — the README's own usage example references a file that doesn't exist in
   the repo. **Effort: S. Risk: low. Impact: makes the README's documented example actually
   runnable.**

## Medium-Priority Improvements

Require more investigation or touch more than one file, but are well-scoped.

6. **Fix `dcrouter`'s CPU dtype crash** (`router_pipeline.md`'s dcrouter entry,
   `dcmodel.py:82`). Cast both tensors to a common dtype before the matmul in
   `compute_similarity`, or gate the fp16 path behind a CUDA-availability check. **Effort: M
   (needs to be tested against both CPU and, ideally, GPU paths). Risk: medium (touches the core
   similarity computation). Impact: unblocks dcrouter/routerdc on CPU-only machines.**

7. **Consolidate the 11-trainer `project_root` bug into one shared helper** — **the single
   highest-value fix identified in Phase 1** (`configuration_system.md`,
   `architecture_decisions.md` decision #3). Add `llmrouter/utils/paths.py` (or similar) with one
   correct `get_project_root()` implementation, and update all 11 affected trainers
   (`knnrouter`, `svmrouter`, `mlprouter`, `mfrouter`, `elorouter`, `graphrouter`, `gmtrouter`,
   `hybrid_llm`, `causallm_router`, `personalizedrouter`, `knnmultiroundrouter`) to use it instead
   of their own copy-pasted, off-by-one computation. **Effort: M (11 files to update, each a
   one-line change, but needs a regression check per router). Risk: medium — changes where 11
   routers' trained models physically land, which could surprise anyone with existing pickled
   models at the old (buggy) path; document as a breaking change for existing saved models.
   Impact: high — fixes a genuine, previously-undiscovered bug affecting the majority of trainable
   routers, and removes an 11-way code duplication.**

8. **Fix or deprecate `llmrouter/serve/`'s broken `RouterAdapter`** — **the second-highest-value
   fix** (`high_level.md`, `architecture_decisions.md` decision #7). Either delete
   `llmrouter/serve/` in favor of `openclaw_router/` (if genuinely superseded), or fix
   `RouterAdapter._load_router` to use the canonical `llmrouter.cli.router_inference.
   ROUTER_REGISTRY` the way `openclaw_router/routers.py`'s `LLMRouterAdapter` already correctly
   does. **Effort: M (needs a decision on deprecate-vs-fix, then either a deletion + doc update or
   a rewrite of the loading logic). Risk: medium — `llmrouter.serve` is public API per its own
   docstring, so deleting it is a breaking change for any external code importing it directly.
   Impact: high — currently, following this module's own documented usage silently returns random
   routing decisions instead of the requested router, with no error.**

9. **Preserve the discarded exception in `llmrouter/models/__init__.py`'s `try/except` guards**
   (`plugin_architecture.md`, `architecture_decisions.md` decision #5). Change `except Exception:
   X = None` to `except Exception as e: X = None; _X_IMPORT_ERROR = e` for the 6 guarded routers,
   and expose these via `list-routers` or a debug flag. **Effort: M. Risk: low. Impact:
   significantly improves debuggability when an optional router silently fails to load.**

## Long-Term Redesign Opportunities

Larger scope, best planned as their own phase(s) rather than folded into quick fixes.

10. **Convert the 29 standalone `tests/train_test/`/`tests/inference_test/` scripts into a real
    pytest suite** (`architecture_decisions.md` decision #6). These already contain working
    per-router train/inference logic (11 of the 13 train scripts and most inference scripts were
    confirmed working in Phase 0/Phase 1) — the work is wrapping them in `assert`-based pytest
    functions with shared fixtures (venv, example data) rather than rewriting logic from scratch.
    **Effort: L. Risk: low (additive, doesn't change router behavior). Impact: very high —
    this is currently the single biggest gap in the project's ability to catch regressions
    automatically, directly serving this contract's standing "testing is mandatory" rule for every
    future phase.**

11. **Investigate and likely fix `list-routers`' eager-import performance cost**
    (`performance_baseline.md`). A lazy-loading path that only reads registry names without fully
    importing every router class (including the `torch-geometric`/`transformers`-heavy ones) could
    plausibly cut the measured 6.44s median significantly. **Effort: L (touches the registry
    construction mechanism used by both listing and actual routing — needs careful testing that
    lazy loading doesn't break the `try/except` optional-router guard behavior).
    Risk: medium. Impact: medium — `list-routers` is a common, cheap-seeming operation; its
    current cost is a poor first impression for new users.**

12. **Formal deep-dive on `llmmultiroundrouter`, `personalizedrouter`, and `router_r1`**
    (`router_pipeline.md` — all three flagged as "not attempted" or "not deep-read" in Phase 1
    given time budget; `llmmultiroundrouter` in particular is the largest class in the repo at
    672 LOC). **Effort: L. Risk: none (read-only). Impact: closes the remaining
    documentation gaps this phase couldn't reach, and `router_r1` specifically would need a GPU
    environment to actually exercise.**

13. **Document external prerequisites the README currently omits** — gated HuggingFace model
    access for `automix`/`causallm_router`, the sibling `TSRouter` repository requirement for
    `tsrouter`, and `router_r1`'s GPU/`vllm` requirement (`router_pipeline.md`'s respective
    entries). **Effort: S per item, README-only change. Risk: none. Impact: medium — turns a
    runtime 401/`FileNotFoundError` surprise into an upfront, documented prerequisite.**
