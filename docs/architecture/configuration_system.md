# Configuration System

See `high_level.md` for the verification-marker legend. This doc closes out Phase 0's Known Issue
#7 ("trained models save relative to the installed package, not the working directory") with a
full source-level explanation — Phase 0 observed the *behavior* as a black box; this document
traces the *mechanism*, and the mechanism turns out to be a genuine, reproducible bug affecting
most (not all) routers, not an intentional convention as Phase 0's framing tentatively suggested.

## Common YAML Schema

Every router config (`configs/model_config_{train,test}/*.yaml`) follows the same top-level
shape, confirmed by reading `knnrouter.yaml`, `mlprouter.yaml`, `graphrouter.yaml`, and
`custom_routers/randomrouter/config.yaml`:

```yaml
data_path:
  query_data_train: '...'      # required for most routers
  query_data_test: '...'
  query_embedding_data: '...'
  routing_data_train: '...'
  routing_data_test: '...'
  llm_data: '...'                # required for every router (candidate model list)
  llm_embedding_data: '...'

model_path:
  ini_model_path: ''             # train config only
  save_model_path: '...'         # train config only
  load_model_path: '...'         # test/inference config only

metric:
  weights:
    performance: 1
    cost: 0
    llm_judge: 0

hparam:
  # router-specific — e.g. knnrouter's n_neighbors, mlprouter's hidden layer sizes

api_endpoint: '...'              # optional, router-level fallback (see below)
```

Not every router uses every field (e.g. `smallest_llm`/`largest_llm` only need `data_path.llm_data`
— confirmed by their lack of a training config entirely, since there's nothing to train).

## Path Resolution — The Actual Mechanism, Traced to Source

**This is the one place Phase 0 left an open question that Phase 1 is specifically positioned to
close**, and the full picture is more nuanced than Phase 0's "package-relative, but internally
consistent" framing — it is **not fully internally consistent**. There are, in fact, **three
different path-resolution mechanisms** in play, verified this session by grepping every router's
`router.py` and `trainer.py` for `project_root` and reading representative examples in full:

### Mechanism 1 — `MetaRouter`'s `DataLoader` (correct, repo-root-relative)

`MetaRouter.__init__` (`llmrouter/models/meta_router.py:50-53`) computes:

```python
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
```

`__file__` here is `meta_router.py`, at `<repo>/llmrouter/models/meta_router.py`. `dirname(__file__)`
= `<repo>/llmrouter/models`; joining with `"../.."` and normalizing = `<repo>` — **the actual repo
root**. This `project_root` is passed to `DataLoader(project_root)` (line 56), which resolves every
`data_path.*` entry against it. **This is why `data_path` entries like
`data/example_data/query_data/default_query_train.jsonl` resolve correctly** in every router,
regardless of which specific router subclass is in use — this mechanism is shared by all 20
routers via inheritance, and none of them override it.

### Mechanism 2 — Per-trainer recomputation (buggy, off-by-one-shallow)

**11 of the 16 trainers** independently recompute their own "project root" inside `trainer.py`,
rather than reusing `MetaRouter`'s already-correct value, using:

```python
project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
```

`__file__` here is e.g. `<repo>/llmrouter/models/knnrouter/trainer.py` — **one directory level
deeper** than `meta_router.py` (it's inside a router-specific subdirectory of `models/`, not
`models/` itself). Three `dirname()` calls from that file reach `<repo>/llmrouter` — **the
package directory, not the repo root** — one level too shallow. This is a straightforward
off-by-one bug: whoever wrote each of these trainers copy-pasted a 3-`dirname()` pattern that
would only be correct for a file living directly in `llmrouter/`, but applied it to a file that's
actually one directory deeper, in `llmrouter/models/<router>/`.

**Confirmed affected** (grep audit, this session, all 16 trainer files checked):
`knnrouter`, `svmrouter`, `mlprouter`, `mfrouter`, `elorouter`, `graphrouter`, `gmtrouter`,
`hybrid_llm`, `causallm_router`, `personalizedrouter`, `knnmultiroundrouter` — 11 trainers, each
independently containing the identical buggy 3-`dirname()` line, confirmed at a specific line
number in each file during this session's audit.

**Correction (Phase 2 — extends this finding's scope):** Phase 2's fix work discovered the
identical buggy 3-`dirname()` pattern *also* independently appears in **each of these 11 routers'
own `router.py`** (not just their `trainer.py`), used to resolve `load_model_path` at inference
time — e.g. `knnrouter/router.py`'s `route_single`/`route_batch` each recompute the same broken
`project_root` before calling `load_model`. This wasn't part of Phase 1's audit (which specifically
looked at `trainer.py` files' save-path resolution) and was only discovered when the Phase 2 fix to
`trainer.py`'s save path caused inference to fail looking in the *old* broken location — proving
the bug's real footprint is 22 buggy call sites across 11 router/trainer file pairs, not 11. Per
the Phase 2 rule that a shared-root-cause bug touching multiple files should be fixed as one unit
rather than stopping at an arbitrary file boundary, both `trainer.py` and `router.py` in all 11
affected routers were updated together. See `phase2_completion_report.md` for the fix commit.

**Consequence, runtime-verified**: `llmrouter train --router knnrouter ...` (Phase 0 and Phase 1's
Milestone 0) saved to `<repo>/llmrouter/saved_models/knnrouter/knnrouter.pkl` — inside the
package — not `<repo>/saved_models/knnrouter/knnrouter.pkl` as the YAML's `save_model_path:
'saved_models/knnrouter/knnrouter.pkl'` would suggest to a reader expecting repo-root-relative
paths. **Fixed in Phase 2** via a shared `llmrouter/utils/paths.py` helper (`resolve_model_path`),
used by both the save side (`trainer.py`) and load side (`router.py`) in all 11 routers, with
automatic one-time migration for any model already saved at the old (buggy) location.

### Mechanism 3 — Router-level override (correct, repo-root-relative, different code path)

**3 routers override `project_root` themselves**, computed correctly:

- `AutomixRouter` (`llmrouter/models/automix/router.py:124`):
  `os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))` — **4**
  `dirname()` calls from `automix/router.py` (one directory deeper than `meta_router.py`, hence one
  more `dirname()` call needed) — correctly lands at the repo root.
- `DCRouter` / `routerdc` (`llmrouter/models/routerdc/router.py:70`): identical 4-`dirname()`
  pattern, same correct result.
- `TSRouter` (`llmrouter/models/tsrouter/router.py:94-96`): `os.path.abspath(os.path.join(
  os.path.dirname(__file__), "../../../.."))` — **this is deliberately one level further still**,
  landing one directory *above* the repo root (verified by counting: `dirname(__file__)` from
  `tsrouter/router.py` + 4 `".."` segments = 5 levels up from the file, vs. `automix`/`routerdc`'s
  4). This is **not the same bug** as Mechanism 2 — it's going one level too far, not too shallow,
  and it does so on purpose: `tsrouter_root = os.path.join(project_root, "TSRouter")` (line 97)
  is explicitly looking for a **sibling repository** next to the LLMRouter checkout (matching
  `router_pipeline.md`'s tsrouter entry — the `FileNotFoundError` observed in Phase 0 was for
  `~/dev/TSRouter/configs/config.yaml`, exactly where this computation points on this machine).
  **[inference]** This looks intentional (accounting for `TSRouter` living outside the repo it's
  cloned alongside), not a copy-paste bug like Mechanism 2's 11 trainers.

### Which Routers Have No `project_root` Reference At All

`largest_llm`, `smallest_llm` (no trainer, no model to save), `router_r1` (no trainer, pretrained),
`llmmultiroundrouter` (no trainer), and both plugin examples `randomrouter`/`thresholdrouter` (no
`project_root` found in either `router.py` or `trainer.py` — **[inference]** likely because
`randomrouter` has no persistent state to save and `thresholdrouter`'s save-path handling, if any,
uses a different mechanism not investigated in this pass).

## Train/Test Config Pairing

**[inference]** Every trainable router has paired `configs/model_config_train/<router>.yaml` and
`configs/model_config_test/<router>.yaml` files with near-identical `data_path`/`hparam` sections
but different `model_path` keys (`save_model_path` in train, `load_model_path` in test) — keeping
these separate rather than one config with both keys present makes the CLI's `train`/`infer`
distinction explicit in the filesystem, and avoids a training config accidentally being reused for
inference with a stale `save_model_path` doing nothing.

## Design Tradeoffs

- Naming a bug-prone recomputation "project_root" identically across 11 files, when it actually
  computes the package directory (not the project root, despite the variable's name), is a real
  readability trap — the variable name actively suggests correctness. A reader skimming any one of
  these 11 trainers in isolation, without cross-referencing `meta_router.py`, would have no reason
  to suspect the two "project_root"s disagree.
- The `DataLoader`-based mechanism (Mechanism 1) is shared/inherited and therefore automatically
  consistent across all 20 routers; the per-trainer mechanism (Mechanism 2) is duplicated and
  therefore inconsistent by construction — this is a direct illustration of why the
  `class_relationships.md`/`training_pipeline.md`'s recommendation to unify trainer-level path
  logic into one shared helper would prevent this entire class of bug.

## Limitations

- Because Mechanism 1 and Mechanism 2 both "work" (neither crashes — they just point at different
  directories), this bug is invisible unless someone specifically goes looking for the saved model
  file afterward, exactly as happened in Phase 0.

## Future Refactoring Opportunities

- Replace all 11 buggy trainer-level `project_root` computations with either (a) a shared
  `llmrouter/utils/paths.py` helper used everywhere, or (b) reusing the router instance's own
  correctly-computed value (`MetaRouter` could expose `self.project_root` as an attribute rather
  than only using it locally inside `__init__` — currently `DataLoader` receives it but the router
  itself never stores it, which is part of why `DCRouter`/`AutomixRouter` had to recompute it
  independently rather than reading it off `self`).
- Rename the variable something more specific than `project_root` in the 11 buggy trainers if the
  underlying path is intentionally left as the package directory (unlikely, given the YAML's own
  `save_model_path: 'saved_models/...'` phrasing implies repo-root-relative intent) — but the
  higher-value fix is correcting the computation, not renaming around it.
