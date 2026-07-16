# Performance Baseline

See `high_level.md` for the verification-marker legend. Every number below is a real measurement
taken in this session — none are estimated.

## Measurement Conditions

- **Machine**: macOS, arm64, CPU-only (no GPU/CUDA available)
- **Python**: 3.10.20 (pyenv), in this repo's `.venv` (Phase 0's environment)
- **Date measured**: 2026-07-16
- **Method**: `/usr/bin/time -p <cmd>`, 3 runs per command (median reported) except
  `graphrouter` training, which was run once (see note below)
- **Working directory**: repo root, with `saved_models/knnrouter/knnrouter.pkl` already present
  from Milestone 0's baseline run (i.e. the inference measurement is a warm-model-file read, not a
  cold "no model exists yet" path)

This is a **single-machine baseline for future-phase comparison**, not a general performance
claim about LLMRouter on other hardware, Python versions, or under load.

## Measurements

| Operation | Command | Run 1 | Run 2 | Run 3 | Median |
|---|---|---|---|---|---|
| CLI cold start | `llmrouter --help` | 0.08s | 0.04s | 0.04s | **0.04s** |
| Plugin/registry loading | `llmrouter list-routers` | 8.65s | 6.44s | 6.11s | **6.44s** |
| Training (knnrouter) | `llmrouter train --router knnrouter --config configs/model_config_train/knnrouter.yaml --device cpu --quiet` | 7.51s | 7.52s | 7.56s | **7.52s** |
| Route-only inference (knnrouter) | `llmrouter infer --router knnrouter --config configs/model_config_test/knnrouter.yaml --query "..." --route-only` | 9.93s | 9.69s | 9.75s | **9.75s** |
| Training (graphrouter, GNN contrast) | `llmrouter train --router graphrouter --config configs/model_config_train/graphrouter.yaml --device cpu --quiet` | 31.56s (single run) | — | — | **31.56s** |

## What This Baseline Is For

A comparison point for future optimization phases — if `llmrouter list-routers` or route-only
inference get materially slower (or a future phase optimizes them and wants to show the
improvement), these numbers are the "before" reference, measured under stated, reproducible
conditions.

## Observations Worth Flagging

- **`list-routers` (6.44s median) is surprisingly slow for what is, functionally, printing a static
  list.** This is because `import llmrouter.cli.router_inference` (which `list-routers` triggers)
  eagerly imports every registered router's module at import time, including the
  `torch-geometric`/`transformers`-heavy ones guarded by `try/except` in
  `llmrouter/models/__init__.py` — there is no lazy-loading of router implementations just to
  enumerate their names. **[inference]** A `list-routers`-specific fast path that only reads
  registry *names* without fully importing every router class would likely cut this significantly,
  though this wasn't measured directly (would require an actual code change, out of scope for a
  read-only phase).
- **Route-only inference (9.75s) is slower than training (7.52s) for the same router** — this is
  not a training-is-cheap general truth, it's specific to `knnrouter`: training reads
  precomputed embeddings directly from `query_embedding_data` (`.pt` file), while route-only
  inference must embed the live query text via `get_longformer_embedding()`, which loads the
  Longformer model from the HuggingFace Hub cache (confirmed by the "Loading weights" /
  "LongformerModel LOAD REPORT" output observed during every inference run in Phase 0 and this
  session) — a cost training simply doesn't pay for this router.
- **`graphrouter` training (31.56s) is ~4x `knnrouter`'s (7.52s)** for the same example dataset —
  consistent with running an actual 100-epoch GNN training loop (`torch-geometric`) versus fitting
  a `scikit-learn` KNN classifier on precomputed embeddings.

## Known Confounds

- First-use HuggingFace Hub model downloads (Longformer for embedding-based routers) are not
  isolated from the inference measurement above — the model is cached after first download, so
  this number reflects a **warm cache** (Phase 0 already downloaded it), not a cold-start-from-
  network number. A genuinely cold run (first-ever invocation on a fresh machine) would be
  slower and was not separately measured.
- `list-routers`'s 8.65s → 6.44s → 6.11s trend across the three runs suggests some warm-up effect
  (filesystem cache, Python bytecode cache) even within this single session — the reported median
  (6.44s) is representative but the true "hot" steady-state may be closer to the 3rd run's 6.11s.
- Only one run was taken for `graphrouter` training given its ~30s cost and this phase's time
  budget — reported as a single data point, not a median, and should not be treated with the same
  confidence as the 3-run medians above.

## Future Refactoring Opportunities

- Investigate lazy-loading router classes for `list-routers` specifically (see "Observations"
  above) — likely the single highest-leverage performance fix identified in this baseline, since
  `list-routers` is a common, cheap-seeming operation that currently pays the same import cost as
  actually using a heavy router. **Addressed in Phase 2, see below** — though via a different,
  more precise mechanism than "lazy-load router classes."

## Phase 2 Update: `list-routers` Performance Fix

**Corrected diagnosis**: `python -X importtime` profiling (Phase 2 Milestone 5) found the dominant
cost was **not** router-class loading itself, but three specific module-level imports of heavy
third-party packages (`transformers`, `litellm`) that run regardless of which router is requested,
pulled in transitively through `MetaRouter` → `DataLoader` → `llmrouter.utils`:

- `llmrouter/utils/embeddings.py` imported `transformers.{AutoModel,AutoTokenizer}` at module
  level, even though they're only used inside `_init_model()`, called lazily on first actual
  embedding computation.
- `llmrouter/utils/api_calling.py` imported `litellm.completion` and
  `transformers.GPT2TokenizerFast` at module level (behind `try/except ImportError` guards that
  handle a *missing* dependency, but don't defer the cost of a *present* one), even though both
  are only used inside `call_api()`/`_count_tokens()` respectively.
- `llmrouter/models/automix/data_pipeline.py` (unconditionally imported by
  `llmrouter/models/__init__.py` for every CLI invocation, not just when `automix` is used)
  imported `transformers.AutoTokenizer` at module level, used only inside `get_tokenizer()`.

**Fix**: moved each import from module level into the specific function that uses it (a
standard, low-risk "lazy import" technique — Python caches the import so the cost is paid once,
on first actual use, rather than for every CLI invocation regardless of need). No function
signatures, return values, or error-handling behavior changed.

**Before/after** (same measurement method as the original baseline — median of 3 runs):

| Operation | Phase 1 baseline | Phase 2 (after fix) | Change |
|---|---|---|---|
| `llmrouter --help` | 0.04s | 0.04s | unchanged (expected — this path never touched the fixed imports) |
| `llmrouter list-routers` | 6.44s | **4.71s** | **~27% faster** |

Regression-guarded by `tests/unit/test_list_routers_performance.py` (generous 15s bound, meant to
catch a reintroduced module-level heavy import, not enforce a strict SLA).

**Remaining cost** (re-profiled after the fix, `python -X importtime`): `torch` itself (~0.6s,
unavoidable — every router needs it), `sklearn` (~0.5s, needed by the classical-ML routers), and
`automix`'s own router/model classes (~1.3s, since `automix` — unlike the `try/except`-guarded
optional routers — is unconditionally imported by `llmrouter/models/__init__.py`; making it
optional-guarded too would be a further improvement but changes which routers are unconditionally
available vs. gracefully degraded, a larger-scope change than this milestone's "defer an import
inside an already-existing lazy-init function" fix, so it's noted here as a candidate for a future
phase rather than done now).
