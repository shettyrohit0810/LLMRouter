# Testing Matrix

Every router's test status, so a contributor can immediately see why any given router is or isn't
covered, and why any skip happens, without archaeology. All rows run under plain `pytest tests/` —
skips print their exact reason; nothing is silently excluded via marker deselection by default.

| Router | Unit | Integration | Regression | Marker | Runs in default `pytest tests/`? |
|---|---|---|---|---|---|
| knnrouter | – | Yes (train+infer) | – | – | Yes |
| svmrouter | – | Yes (train+infer) | – | – | Yes |
| mfrouter | – | Yes (train+infer) | – | – | Yes |
| mlprouter | – | Yes (train+infer) | – | – | Yes |
| elorouter | – | Yes (train+infer) | – | – | Yes |
| graphrouter | – | Yes (train+infer, ~30s) | – | – | Yes |
| smallest_llm | – | Yes (infer) | – | – | Yes |
| largest_llm | – | Yes (infer) | – | – | Yes |
| randomrouter (plugin) | – | Yes (infer) | – | – | Yes |
| hybrid_llm | – | Yes (train+infer) | Yes (config-fix regression) | – | Yes |
| gmtrouter | – | Skip (separate data gap) | Yes (constructor-fix regression) | manual | Yes (skip shown) |
| dcrouter / routerdc | Yes (dtype fix, <1s) | Yes (bounded, fake backbone, ~9s) | Yes (both of the above) | – | Yes |
| knnmultiroundrouter | – | Skip (not yet exercised) | Yes (import-fix regression) | manual | Yes (skip shown) |
| llmmultiroundrouter | – | Skip (not yet exercised) | Yes (import-fix regression) | manual | Yes (skip shown) |
| thresholdrouter (plugin) | – | Skip (missing example config) | – | manual | Yes (skip shown) |
| automix | – | Skip (gated HF model) | – | gated_model | Yes (skip shown) |
| causallm_router | – | Skip (gated HF model + hardcoded cuda) | – | gated_model | Yes (skip shown) |
| tsrouter | – | Skip (external sibling repo) | – | external_repository | Yes (skip shown) |
| router_r1 | – | Skip (requires GPU) | – | gpu | Yes (skip shown) |
| personalizedrouter | – | Skip (not yet exercised) | – | manual | Yes (skip shown) |

Plus non-router-specific tests: `tests/unit/test_paths.py` (7 cases — the path-resolution/
migration helper), `tests/test_plugin_system.py` (3 cases — plugin discovery, pre-existing),
`tests/test_openclaw_http_tool_calls.py` (5 cases — OpenClaw HTTP layer, pre-existing),
`tests/test_websocket.py` (1 case, now marked `@pytest.mark.skip`/`manual` — requires a live
OpenClaw server on `ws://localhost:8000`; previously invisible since nothing ran the full `tests/`
tree, but once `pytest tests/` became a single working command in this milestone, it surfaced as
an actual failure rather than an absence — marked skip with a clear reason, consistent with every
other capability-gated test here, rather than left failing by default).

## Running the Suite

```bash
pytest tests/                     # everything -- runnable tests execute, blocked ones skip with a reason
pytest tests/unit/                # fast, isolated tests only
pytest tests/integration/         # router train/infer tests (a few take ~10-30s each; full run ~2 min)
pytest tests/regression/          # bug-fix-pinned tests
pytest -m "not gpu and not gated_model and not external_repository"  # exclude known-blocked categories explicitly
```

## What Changed From Phase 0/1

Previously, only 8 of ~37 files under `tests/` were pytest-collectible at all (the rest were
standalone `argparse`+`__main__` scripts, and `pytest tests/` failed at collection outright due to
duplicate module basenames across `train_test/`/`inference_test/`). `pytest tests/` is now a single
command that runs the entire suite. Standalone scripts for routers that were successfully converted
to `tests/integration/` were removed (`git rm`, not left as dead duplicates); scripts for routers
that remain blocked or not-yet-exercised were left in place under `tests/train_test/`/
`tests/inference_test/` as manual verification tools, since deleting working reproduction logic for
a future phase's use would be a real loss, not a cleanup.
