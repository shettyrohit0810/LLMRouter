# Phase 2 — Stabilization & Refactoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix every bug verified in Phase 1, reduce the duplication Phase 1 identified, standardize
configuration handling, improve `list-routers` performance, add lint/format/type-check tooling,
and convert the standalone verification scripts into a real, categorized pytest suite — all without
changing external CLI behavior, adding new product features, or redesigning the architecture.

**Architecture:** Each bug fix follows reproduce → fix → test → document (per the user's rule 9).
Each refactor is preceded by a characterization test locking down current behavior, then the
refactor, then the same test re-run to prove behavior didn't change (per rule 8). The riskiest fix
— the 11-trainer path bug — gets a dedicated shared helper plus an automatic legacy-path migration
shim per the user's detailed spec, not a silent behavior change.

**Tech Stack:** Existing `.venv` (Python 3.10.20), `pytest` (already used), `ruff` (new dev-only
dependency, format + lint in one tool), `mypy` (new dev-only dependency, run in lenient/report mode
— this codebase currently has near-zero type hints, so this phase fixes types only in files it
touches, not a full-codebase type-hint pass, which would be its own project).

---

## Deliverable-to-Rule Coverage Map

| Phase 2 rule/milestone | Where addressed |
|---|---|
| M0 Phase Validation | Milestone 0 below |
| M1 Bug Fixes (6 items) | Milestones 1.1-1.6 below |
| M2 Test Suite (unit/integration/regression + capability markers) | Milestone 2 below |
| M3 Refactoring (parse_size, registry merge, trainer path logic, config loading, helpers) | Milestone 3 below (trainer path logic already resolved by M1.2 — noted, not repeated) |
| M4 Configuration Cleanup | Milestone 4 below |
| M5 Performance (list-routers, imports, filesystem scans) | Milestone 5 below |
| M6 Code Quality (formatter, linter, type checker, docstrings, type hints) | Milestone 6 below |
| M7 Documentation (update architecture docs + phase2_completion_report.md) | Milestone 7 below |
| Rule 8 (every refactor covered by tests) | Every refactor task below has a "characterization test" step before the change |
| Rule 9 (every bug fix documents root cause/files/risk/validation) | Every bug fix task below has these four fields explicitly |
| Rule 10 (commit after every milestone) | End of every milestone below |
| Rule 1 (only fix Phase 1-verified issues) | Every fix cites its exact Phase 1 doc/finding |
| Rules 2-6 (no redesign/REST/auth/DB/k8s) | Nothing in this plan touches any of those — verified by scope review below |

**Scope review confirming rules 2-6 are respected:** no task below adds an HTTP endpoint beyond
what `openclaw_router` already has, no task adds authentication/authorization, no task adds a
database or persistent store beyond the existing pickle/JSON/JSONL files, no task adds container
orchestration. All changes are Python-level fixes, refactors, tests, tooling config, and docs.

---

## Milestone 0: Phase Validation

**Files:** none created — verification only.

- [ ] **Step 1: Confirm HEAD is at the Phase 1 tag**

```bash
cd /Users/shettyrohit0810/dev/LLMRouter
git log -1 --oneline
git tag --points-at HEAD
```

Expected: HEAD is `a99ff0d`, tag `phase-1-architecture-complete` points at it (already confirmed
during planning — no checkout needed since no commits have landed since the tag).

- [ ] **Step 2: Run the full existing test suite**

```bash
source .venv/bin/activate
pytest tests/test_plugin_system.py tests/test_openclaw_http_tool_calls.py -v
```

Expected: 8 passed (matches every prior baseline in Phase 0/1).

- [ ] **Step 3: Run repo_metrics.py**

```bash
python scripts/repo_metrics.py
```

Expected: exits 0, matches the numbers already in `docs/metrics/repository_metrics.md` (177 Python
files, 35261 LOC, 127 classes, 850 functions) plus whatever the doc-file count is now (not
load-bearing — only the Python/router/CLI/config/test counts matter for the baseline).

- [ ] **Step 4: Verify all Phase 1 documentation exists**

```bash
ls docs/architecture/*.md | wc -l   # expect 17
```

- [ ] **Step 5: Re-run the Milestone 0 baseline commands from Phase 1** (train + route-only infer)
  to establish this phase's fresh "before" snapshot:

```bash
llmrouter list-routers
llmrouter train --router knnrouter --config configs/model_config_train/knnrouter.yaml --device cpu
llmrouter infer --router knnrouter --config configs/model_config_test/knnrouter.yaml --query "phase2 baseline" --route-only
```

Record these results — Milestone 9-equivalent (Phase 2's final validation) diffs against this.

**Validation:** All 5 steps produce output matching Phase 1's final state exactly. If anything
differs, STOP — investigate before starting any fix (same principle as Phase 1's M0).

No commit (nothing changed).

---

## Milestone 1: Bug Fixes

**Files (summary, detail per task below):**
- Create: `llmrouter/utils/paths.py`, `tests/unit/test_paths.py`, `tests/regression/test_gmtrouter_construction.py`, `tests/regression/test_hybrid_llm_config.py`, `tests/regression/test_dcrouter_dtype.py`, `tests/regression/test_multiround_router_imports.py`, `docs/architecture/decisions/0001-openclaw-server-deprecation.md`
- Modify: `llmrouter/models/gmtrouter/router.py`, `configs/model_config_train/hybrid_llm.yaml`, `llmrouter/models/routerdc/dcmodel.py`, `llmrouter/models/__init__.py`, all 11 trainers with the path bug, `llmrouter/serve/__init__.py`, `llmrouter/serve/server.py`

### Task 1.1: Fix GMTRouter constructor bug

**Root cause:** `GMTRouter.__init__` (`llmrouter/models/gmtrouter/router.py:61`) calls
`super().__init__(yaml_path=yaml_path)` without passing `model=`, but `MetaRouter.__init__`
(`llmrouter/models/meta_router.py:26`) requires `model` as a non-defaulted positional argument.
Source-traced in Phase 1's `class_relationships.md` and `router_pipeline.md`.

- [ ] **Step 1: Write the failing (reproduction) test**

Create `tests/regression/test_gmtrouter_construction.py`:

```python
import os
import pytest

CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "configs", "model_config_train", "gmtrouter.yaml",
)


def test_gmtrouter_constructs_without_error():
    """Regression test for the Phase 1-verified missing model= bug."""
    from llmrouter.models.gmtrouter.router import GMTRouter

    router = GMTRouter(CONFIG)
    assert router is not None
    assert hasattr(router, "route_single")
```

- [ ] **Step 2: Run it, confirm it fails with the expected error**

```bash
pytest tests/regression/test_gmtrouter_construction.py -v
```

Expected: FAIL with `TypeError: MetaRouter.__init__() missing 1 required positional argument:
'model'`.

- [ ] **Step 3: Fix it**

Read `llmrouter/models/gmtrouter/router.py:1-65` to confirm `GMTRouterModel` is already imported
(line 21, per Phase 1's research) and what arguments its constructor needs (read
`llmrouter/models/gmtrouter/models.py` if `GMTRouterModel`'s signature isn't obvious from the
import alone). Change:

```python
# before
super().__init__(yaml_path=yaml_path)

# after (pattern matches every other router, e.g. custom_routers/randomrouter/router.py)
model = GMTRouterModel(...)   # exact constructor args determined by reading models.py
super().__init__(model=model, yaml_path=yaml_path)
```

If `GMTRouterModel` needs config values only available after `self.cfg` is loaded (i.e. after
`super().__init__` runs), use the same two-phase pattern `TSRouter` uses (`dummy_model =
nn.Identity()` passed to `super().__init__` first, real model attached to `self.model` afterward if
needed) — check `tsrouter/router.py:87-89` for the exact precedent before deciding which pattern
fits GMTRouter's actual data dependencies.

- [ ] **Step 4: Run the test again, confirm it passes**

```bash
pytest tests/regression/test_gmtrouter_construction.py -v
```

Expected: PASS.

- [ ] **Step 5: Manually verify training still works end-to-end**

```bash
llmrouter train --router gmtrouter --config configs/model_config_train/gmtrouter.yaml --device cpu
```

Expected: no longer crashes at construction (may surface a *different*, later error if there's more
to GMTRouter than the constructor bug — if so, document that as a newly-discovered issue in the fix
report rather than silently expanding scope to fix it too, per rule 1: only fix Phase 1-verified
issues).

**Files Modified:** `llmrouter/models/gmtrouter/router.py`, new `tests/regression/
test_gmtrouter_construction.py`.

**Regression Risk:** Low — change is isolated to one router's constructor; no other router imports
or depends on `GMTRouter`.

**Validation Steps:** Steps 2 and 4 above (test fails before fix, passes after), plus Step 5's
manual training run.

### Task 1.2: Fix trainer `project_root`/`save_model_path` bug (with legacy-path migration)

**Root cause:** 11 of 16 trainers (`knnrouter`, `svmrouter`, `mlprouter`, `mfrouter`, `elorouter`,
`graphrouter`, `gmtrouter`, `hybrid_llm`, `causallm_router`, `personalizedrouter`,
`knnmultiroundrouter`) independently compute `project_root = os.path.dirname(os.path.dirname(
os.path.dirname(__file__)))` — one `dirname()` call too few, landing at `<repo>/llmrouter`
(the package directory) instead of `<repo>` (the actual repo root). Fully traced in Phase 1's
`configuration_system.md`.

- [ ] **Step 1: Write the shared canonical path helper**

Create `llmrouter/utils/paths.py`:

```python
"""Canonical, single-source-of-truth path resolution for LLMRouter.

Introduced in Phase 2 to replace 11 independently-duplicated,
off-by-one-buggy `project_root` computations (see
docs/architecture/configuration_system.md for the full trace).
"""
import os
import warnings

_LEGACY_MIGRATION_DISABLED_ENV = "LLMROUTER_DISABLE_LEGACY_MIGRATION"


def get_project_root() -> str:
    """Return the LLMRouter repository root (parent of the `llmrouter/` package).

    Computed the same way MetaRouter.__init__ already correctly computes it
    for `data_path` resolution -- this function exists so every trainer can
    reuse that one correct computation instead of re-deriving it.
    """
    # llmrouter/utils/paths.py -> llmrouter/utils -> llmrouter -> <repo root>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_legacy_project_root() -> str:
    """Return the buggy pre-Phase-2 "project root" (actually the llmrouter/ package dir).

    Exists only so `resolve_model_path` can check the legacy save location
    for migration purposes. Do not use this for anything else.
    """
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resolve_model_path(relative_path: str, for_saving: bool) -> str:
    """Resolve a `model_path.*` YAML value to an absolute path.

    For saving: always resolves to the canonical (repo-root-relative) location.
    For loading: checks the canonical location first; if not found, checks the
    legacy (pre-Phase-2) location and, if found there, migrates (copies) the
    file to the canonical location, emits a DeprecationWarning, and returns
    the canonical path. Migration is skipped if
    `LLMROUTER_DISABLE_LEGACY_MIGRATION` is set to a truthy value, in which
    case the legacy path is returned as-is (with a warning) if that's the
    only place the file exists.
    """
    canonical_root = get_project_root()
    canonical_path = os.path.join(canonical_root, relative_path)

    if for_saving:
        os.makedirs(os.path.dirname(canonical_path), exist_ok=True)
        return canonical_path

    if os.path.exists(canonical_path):
        return canonical_path

    legacy_path = os.path.join(get_legacy_project_root(), relative_path)
    if not os.path.exists(legacy_path):
        # Neither location has it -- return canonical path, let the caller's
        # own "file not found" handling surface a clear error as it does today.
        return canonical_path

    migration_disabled = os.environ.get(_LEGACY_MIGRATION_DISABLED_ENV, "").lower() in (
        "1", "true", "yes",
    )
    if migration_disabled:
        warnings.warn(
            f"Found model at legacy path {legacy_path!r} (pre-Phase-2 buggy "
            f"location). Automatic migration is disabled via "
            f"{_LEGACY_MIGRATION_DISABLED_ENV}=1 -- using the legacy path "
            f"directly. Unset that variable to migrate automatically.",
            DeprecationWarning,
            stacklevel=2,
        )
        return legacy_path

    os.makedirs(os.path.dirname(canonical_path), exist_ok=True)
    import shutil
    shutil.copy2(legacy_path, canonical_path)
    warnings.warn(
        f"Migrated model from legacy path {legacy_path!r} to canonical path "
        f"{canonical_path!r}. This is a one-time migration caused by a "
        f"pre-Phase-2 path-resolution bug (see "
        f"docs/architecture/configuration_system.md). The legacy path is "
        f"not deleted, but all future loads will use the canonical path. "
        f"Set {_LEGACY_MIGRATION_DISABLED_ENV}=1 to disable this "
        f"auto-migration behavior. Legacy-path support is expected to be "
        f"removed no sooner than Phase 3.",
        DeprecationWarning,
        stacklevel=2,
    )
    return canonical_path
```

- [ ] **Step 2: Write unit tests covering all 6 required scenarios**

Create `tests/unit/test_paths.py` (uses `tmp_path`/monkeypatching, not the real repo, so it's fast
and isolated):

```python
import os
import shutil
import warnings
import pytest
from llmrouter.utils import paths


@pytest.fixture
def fake_repo(tmp_path, monkeypatch):
    """Create a fake repo tree and point paths.py at it."""
    repo_root = tmp_path / "repo"
    llmrouter_dir = repo_root / "llmrouter" / "utils"
    llmrouter_dir.mkdir(parents=True)
    fake_paths_file = llmrouter_dir / "paths.py"
    fake_paths_file.write_text("# fake")
    monkeypatch.setattr(paths, "__file__", str(fake_paths_file))
    return repo_root


def test_new_path_only(fake_repo):
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(canonical))
    with open(canonical, "w") as f:
        f.write("canonical")
    resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)
    assert resolved == canonical


def test_legacy_path_only_migrates(fake_repo):
    legacy_root = str(fake_repo / "llmrouter")
    legacy_path = os.path.join(legacy_root, "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy_path))
    with open(legacy_path, "w") as f:
        f.write("legacy")

    with pytest.warns(DeprecationWarning, match="Migrated model"):
        resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert resolved == canonical
    assert os.path.exists(canonical)
    assert open(canonical).read() == "legacy"


def test_both_paths_present_prefers_canonical(fake_repo):
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(canonical))
    os.makedirs(os.path.dirname(legacy))
    open(canonical, "w").write("canonical")
    open(legacy, "w").write("legacy")

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # no migration warning should fire
        resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)
    assert resolved == canonical
    assert open(resolved).read() == "canonical"


def test_missing_model_returns_canonical_path_for_clear_error(fake_repo):
    resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert resolved == canonical
    assert not os.path.exists(resolved)


def test_migration_happens_once_then_uses_canonical(fake_repo):
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy))
    open(legacy, "w").write("legacy")

    with pytest.warns(DeprecationWarning, match="Migrated model"):
        first = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # second call: no warning, canonical already exists
        second = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    assert first == second


def test_disable_migration_env_var(fake_repo, monkeypatch):
    monkeypatch.setenv("LLMROUTER_DISABLE_LEGACY_MIGRATION", "1")
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy))
    open(legacy, "w").write("legacy")

    with pytest.warns(DeprecationWarning, match="disabled"):
        resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    assert resolved == legacy
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert not os.path.exists(canonical)
```

- [ ] **Step 3: Run the new unit tests, confirm all pass**

```bash
pytest tests/unit/test_paths.py -v
```

Expected: 7 passed (6 scenarios + the "both paths" test, matching the user's exact required list:
new path only, legacy path only, both paths present, missing model, migration success, repeated
loads after migration — plus the disable-env-var test).

- [ ] **Step 4: Update each of the 11 affected trainers**

For each of `knnrouter`, `svmrouter`, `mlprouter`, `mfrouter`, `elorouter`, `graphrouter`,
`gmtrouter`, `hybrid_llm`, `causallm_router`, `personalizedrouter`, `knnmultiroundrouter`'s
`trainer.py`: replace the buggy `project_root = os.path.dirname(os.path.dirname(os.path.dirname(
__file__)))` + manual `os.path.join(project_root, router.cfg["model_path"]["save_model_path"])`
pattern with:

```python
from llmrouter.utils.paths import resolve_model_path

# for save:
self.save_model_path = resolve_model_path(
    router.cfg["model_path"]["save_model_path"], for_saving=True
)
# for load (in the router's __init__ or wherever load_model_path is resolved):
load_path = resolve_model_path(
    router.cfg["model_path"]["load_model_path"], for_saving=False
)
```

Exact line numbers per file are in Phase 1's `configuration_system.md` audit table (re-confirm
each with `grep -n "project_root" llmrouter/models/<name>/trainer.py` before editing, since line
numbers may drift slightly from Phase 1's snapshot).

- [ ] **Step 5: Manual end-to-end verification for 3 representative trainers**

```bash
rm -rf llmrouter/saved_models saved_models   # clean slate
llmrouter train --router knnrouter --config configs/model_config_train/knnrouter.yaml --device cpu
ls saved_models/knnrouter/knnrouter.pkl   # expect: exists at the NEW canonical (repo-root) location
llmrouter infer --router knnrouter --config configs/model_config_test/knnrouter.yaml --query "test" --route-only
# expect: success, loads from saved_models/knnrouter/ (canonical), no warning (nothing at legacy path)

llmrouter train --router mlprouter --config configs/model_config_train/mlprouter.yaml --device cpu
llmrouter train --router elorouter --config configs/model_config_train/elorouter.yaml --device cpu
ls saved_models/mlprouter/ saved_models/elorouter/   # expect: both exist at canonical location
```

- [ ] **Step 6: Manual verification of the migration path**

```bash
# Simulate a pre-Phase-2 model existing only at the legacy location:
mkdir -p llmrouter/saved_models/svmrouter
llmrouter train --router svmrouter --config configs/model_config_train/svmrouter.yaml --device cpu
# ^ this now saves to the NEW canonical location (saved_models/svmrouter/), not legacy --
#   so to actually test migration, manually place a file at the legacy path instead:
rm -rf saved_models/svmrouter llmrouter/saved_models/svmrouter
mkdir -p llmrouter/saved_models/svmrouter
cp saved_models/knnrouter/knnrouter.pkl llmrouter/saved_models/svmrouter/svmrouter.pkl  # fake legacy artifact
llmrouter infer --router svmrouter --config configs/model_config_test/svmrouter.yaml --query "migration test" --route-only
```

Expected: a `DeprecationWarning` printed mentioning "Migrated model", and
`saved_models/svmrouter/svmrouter.pkl` now exists (copied from the legacy location).

**Files Modified:** New `llmrouter/utils/paths.py`, `tests/unit/test_paths.py`; modified `trainer.py`
in 11 router subpackages (list above).

**Regression Risk:** Medium — touches save/load paths for 11 of 16 trainable routers. Mitigated by:
unit tests covering all path-resolution branches, manual end-to-end verification for 3 routers
spanning different algorithm types (classical ML, neural, statistical), and the migration shim
itself being the backward-compatibility safety net for anyone with existing legacy-path artifacts.

**Validation Steps:** Steps 3, 5, 6 above.

### Task 1.3: Fix duplicate multi-round router loading

**Root cause:** `KNNMultiRoundRouter`/`LLMMultiRoundRouter` are never imported in
`llmrouter/models/__init__.py`, so `from llmrouter.models import X` fails with `ImportError` even
though the CLI works (it imports them directly from their submodules). Source-traced in Phase 1's
`plugin_architecture.md`.

- [ ] **Step 1: Write the failing (reproduction) test**

Create `tests/regression/test_multiround_router_imports.py`:

```python
def test_knnmultiroundrouter_importable_from_package():
    from llmrouter.models import KNNMultiRoundRouter
    assert KNNMultiRoundRouter is not None


def test_llmmultiroundrouter_importable_from_package():
    from llmrouter.models import LLMMultiRoundRouter
    assert LLMMultiRoundRouter is not None


def test_cli_still_works_for_both_routers():
    from llmrouter.cli.router_inference import ROUTER_REGISTRY
    assert "knnmultiroundrouter" in ROUTER_REGISTRY
    assert "llmmultiroundrouter" in ROUTER_REGISTRY
```

- [ ] **Step 2: Run it, confirm the first two fail**

```bash
pytest tests/regression/test_multiround_router_imports.py -v
```

Expected: first two FAIL with `ImportError`, third PASSES (CLI path already works).

- [ ] **Step 3: Fix `llmrouter/models/__init__.py`**

Add, following the existing `try/except` pattern used for the other optional routers:

```python
try:
    from .knnmultiroundrouter import KNNMultiRoundRouter
    from .knnmultiroundrouter import KNNMultiRoundRouterTrainer
except Exception:
    KNNMultiRoundRouter = None
    KNNMultiRoundRouterTrainer = None

try:
    from .llmmultiroundrouter import LLMMultiRoundRouter
except Exception:
    LLMMultiRoundRouter = None
```

And add both to `__all__`. (Check whether `knnmultiroundrouter`/`llmmultiroundrouter` submodules
export a `Trainer` class under those exact names first — confirmed in Phase 1:
`KNNMultiRoundRouterTrainer` exists; `LLMMultiRoundRouter` has no trainer per Phase 1's finding, so
only the router class is imported for it.)

- [ ] **Step 4: Run the tests again, confirm all pass**

```bash
pytest tests/regression/test_multiround_router_imports.py -v
```

- [ ] **Step 5: Confirm `pytest tests/` collection is no longer broken by this**

(Full collection fix also needs Task 2's `__init__.py` files for `train_test`/`inference_test` —
note here as a partial validation, full validation happens in Milestone 2.)

**Files Modified:** `llmrouter/models/__init__.py`, new `tests/regression/
test_multiround_router_imports.py`.

**Regression Risk:** Low — purely additive (adding exports that weren't there), doesn't remove or
change the existing CLI-side direct-submodule-import path.

**Validation Steps:** Steps 2 and 4 above.

### Task 1.4: Fix hybrid_llm configuration issue

**Root cause:** `configs/model_config_train/hybrid_llm.yaml`'s `hparam.large:
'mixtral-8x22b-instruct-v0.1'` is not a column in `data/example_data/routing_data/
default_routing_train_data.jsonl`, causing `pivot.dropna(subset=[small, large])` to raise
`KeyError`. Source-traced in Phase 1's `router_pipeline.md`.

- [ ] **Step 1: Identify which models actually exist in the example routing data**

```bash
source .venv/bin/activate
python -c "
import pandas as pd
df = pd.read_json('data/example_data/routing_data/default_routing_train_data.jsonl', lines=True)
print(sorted(df['model_name'].unique()))
"
```

- [ ] **Step 2: Write the failing (reproduction) test**

Create `tests/regression/test_hybrid_llm_config.py`:

```python
import os
import pytest

CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "configs", "model_config_train", "hybrid_llm.yaml",
)


def test_hybrid_llm_constructs_with_default_config():
    """Regression test for the Phase 1-verified config/data mismatch bug."""
    from llmrouter.models.hybrid_llm.router import HybridLLMRouter

    router = HybridLLMRouter(CONFIG)
    assert router is not None
```

- [ ] **Step 3: Run it, confirm it fails with `KeyError`**

- [ ] **Step 4: Fix the config**

Edit `configs/model_config_train/hybrid_llm.yaml`'s `hparam.large` to a model name confirmed
present in Step 1's output (keeping `hparam.small` as `'qwen2.5-7b-instruct'`, already confirmed
present per Phase 0's observed log output, unless Step 1 shows otherwise).

- [ ] **Step 5: Run the test again, confirm it passes; then run full training**

```bash
pytest tests/regression/test_hybrid_llm_config.py -v
llmrouter train --router hybrid_llm --config configs/model_config_train/hybrid_llm.yaml --device cpu
```

**Files Modified:** `configs/model_config_train/hybrid_llm.yaml`, new `tests/regression/
test_hybrid_llm_config.py`.

**Regression Risk:** Low — config-only change, only affects `hybrid_llm`'s example training run.

**Validation Steps:** Steps 3 and 5 above.

### Task 1.5: Fix dcrouter dtype issue

**Root cause:** `compute_similarity` (`llmrouter/models/routerdc/dcmodel.py:82`) does `input1 @
input2.T` where one tensor is `float16` and the other `float32`, raising `RuntimeError` on CPU.
Source-traced in Phase 1's `router_pipeline.md`.

- [ ] **Step 1: Write the failing (reproduction) test**

Create `tests/regression/test_dcrouter_dtype.py`:

```python
import os
import pytest

CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "configs", "model_config_train", "routerdc.yaml",
)


def test_dcrouter_trains_on_cpu_without_dtype_error():
    """Regression test for the Phase 1-verified fp16/fp32 dtype mismatch."""
    from llmrouter.models.routerdc.router import DCRouter
    from llmrouter.models.routerdc.trainer import DCTrainer

    router = DCRouter(CONFIG)
    trainer = DCTrainer(router=router, device="cpu")
    trainer.train()  # should not raise RuntimeError about dtype mismatch
```

- [ ] **Step 2: Run it, confirm it fails with the exact dtype `RuntimeError`**

- [ ] **Step 3: Read `dcmodel.py:82` and its surrounding context** to determine which tensor is
  fp16 and why (likely a half-precision optimization path not guarded by a CUDA check) — read at
  least 30 lines of context before deciding the fix, since blindly casting could silently break
  intended GPU-side mixed-precision behavior.

- [ ] **Step 4: Fix**

Most likely fix (confirm against actual code before applying): cast both operands to a common
dtype before the matmul, only when not on a CUDA device where the fp16 path is intentional:

```python
# before
return (input1 @ input2.T) / ...

# after
if input1.dtype != input2.dtype:
    input2 = input2.to(input1.dtype)
return (input1 @ input2.T) / ...
```

If the actual code structure differs from this assumption once Step 3's read is done, adapt the
fix to match — the principle (align dtypes before the matmul, prefer promoting to the
higher-precision dtype rather than truncating) holds regardless of the exact surrounding code.

- [ ] **Step 5: Run the test again, confirm it passes**

```bash
pytest tests/regression/test_dcrouter_dtype.py -v
```

- [ ] **Step 6: If the fix works, this satisfies "if safely fixable" per the milestone's phrasing.
  If Step 3's investigation reveals the fix is riskier than expected (e.g. it's load-bearing for
  a GPU code path this session can't test), STOP and document it as "investigated, not fixed —
  needs GPU access to validate safely" in the fix report instead of applying an unverified change.**

**Files Modified:** `llmrouter/models/routerdc/dcmodel.py`, new `tests/regression/
test_dcrouter_dtype.py`.

**Regression Risk:** Medium — touches a core similarity computation; mitigated by the dtype-align
being a minimal, targeted change and the reproduction test directly exercising the fixed path. If
Step 6's escape hatch is used instead, risk is zero (no change made).

**Validation Steps:** Steps 2 and 5 above (or Step 6's documented deferral).

### Task 1.6: `llmrouter/serve` controlled deprecation

**Root cause:** Two parallel OpenClaw server implementations exist; `llmrouter/serve/`'s
`RouterAdapter` only loads from `custom_routers/*` and silently falls back to random selection for
any of the 18 built-in routers, while `openclaw_router/`'s `LLMRouterAdapter` correctly uses the
canonical registry. Both runtime-verified in Phase 1's `high_level.md`.

- [ ] **Step 1: Confirm `llmrouter/serve` is not used by the CLI, tests, or docs beyond its own
  docstring** (already established in Phase 1 — re-confirm with a quick grep before proceeding):

```bash
grep -rn "from llmrouter.serve\|import llmrouter.serve" --include="*.py" . | grep -v "^./llmrouter/serve/"
grep -rn "llmrouter.serve\|llmrouter/serve" README.md
```

Expected: no hits outside `llmrouter/serve/` itself and its own docstring — confirming it's an
orphaned public-API surface, not referenced anywhere else.

- [ ] **Step 2: Add a runtime deprecation warning**

In `llmrouter/serve/__init__.py`, wrap `create_app`/`run_server` to emit a warning on first call:

```python
import warnings

def create_app(*args, **kwargs):
    warnings.warn(
        "llmrouter.serve is deprecated and known to incorrectly load built-in "
        "routers (see docs/architecture/decisions/0001-openclaw-server-deprecation.md). "
        "Use openclaw_router (the 'llmrouter serve' CLI command) instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    from .server import create_app as _create_app
    return _create_app(*args, **kwargs)

def run_server(*args, **kwargs):
    warnings.warn(
        "llmrouter.serve is deprecated -- use openclaw_router instead. "
        "See docs/architecture/decisions/0001-openclaw-server-deprecation.md.",
        DeprecationWarning,
        stacklevel=2,
    )
    from .server import run_server as _run_server
    return _run_server(*args, **kwargs)
```

- [ ] **Step 3: Add a module-level docstring update** pointing to `openclaw_router` and the ADR, at
  the top of `llmrouter/serve/server.py` (keep the existing docstring content, add a deprecation
  notice above it).

- [ ] **Step 4: Write the ADR**

Create `docs/architecture/decisions/0001-openclaw-server-deprecation.md`:

```markdown
# ADR 0001: Deprecate llmrouter/serve in favor of openclaw_router

## Status
Accepted (Phase 2)

## Context
Two OpenAI-compatible server implementations exist: `llmrouter/serve/` and `openclaw_router/`.
Phase 1 found the CLI's `serve` subcommand wires only to `openclaw_router` (`llmrouter/cli/
router_main.py:266`), and runtime-verified that `llmrouter/serve/`'s `RouterAdapter` only loads
routers from `custom_routers/*`, silently falling back to random selection for any of the 18
built-in routers -- while `openclaw_router/`'s `LLMRouterAdapter` correctly uses the canonical
`llmrouter.cli.router_inference.ROUTER_REGISTRY`.

## Decision
`openclaw_router/` is the canonical, supported OpenAI-compatible server implementation.
`llmrouter/serve/` is deprecated: it now emits a `DeprecationWarning` on use (Phase 2) but is not
deleted or functionally changed, since a public docstring documents it as directly importable and
this phase preserves backward compatibility wherever possible.

## Why Not Delete Immediately
No usage of `llmrouter.serve` was found in the CLI, tests, or README beyond its own docstring
(confirmed by grep, Phase 2 Milestone 1), suggesting low actual usage risk -- but "low observed
risk in this repo" isn't the same as "zero external usage," since it's public API. Removing it
outright without a deprecation window would be a needless breaking change for the sake of a
same-phase cleanup that isn't blocking anything else in Phase 2's scope.

## Removal Plan
- Phase 2: deprecation warning added (this ADR).
- Phase 3 or later: if no objection/usage surfaces, delete `llmrouter/serve/` and update
  `openclaw_router/README.md`/the top-level README if either still references it.

## Reusable Logic Identified (not migrated yet)
`llmrouter/serve/server.py`'s `RouterAdapter.route()` method's fuzzy model-name matching (falling
back to substring matching if an exact match isn't found) is not obviously present in
`openclaw_router/routers.py`'s `LLMRouterAdapter.route()` -- worth a follow-up comparison in a
future phase to check whether this behavior should be ported over before deletion, not something
Phase 2 evaluates further (scope: identify, not migrate, per this phase's instructions).
```

- [ ] **Step 5: Write regression tests**

Create/extend a test verifying: (a) `openclaw_router` continues to work (reuse the runtime check
from Phase 1: instantiate `LLMRouterAdapter('knnrouter')`, confirm it loads the real router, not
random fallback); (b) `llmrouter.serve.create_app` emits `DeprecationWarning` rather than failing
silently:

```python
# tests/regression/test_serve_deprecation.py
import warnings
import pytest


def test_openclaw_router_still_loads_builtin_routers():
    from openclaw_router.routers import LLMRouterAdapter
    adapter = LLMRouterAdapter("knnrouter")
    assert adapter.router is not None
    assert type(adapter.router).__name__ == "KNNRouter"


def test_llmrouter_serve_emits_deprecation_warning():
    from llmrouter.serve import create_app
    with pytest.warns(DeprecationWarning, match="deprecated"):
        try:
            create_app(config_path="configs/openclaw_example.yaml")
        except Exception:
            pass  # may fail for unrelated config reasons -- only the warning is under test here
```

- [ ] **Step 6: Run the new tests**

```bash
pytest tests/regression/test_serve_deprecation.py -v
```

**Files Modified:** `llmrouter/serve/__init__.py`, `llmrouter/serve/server.py` (docstring only), new
`docs/architecture/decisions/0001-openclaw-server-deprecation.md`, new `tests/regression/
test_serve_deprecation.py`.

**Regression Risk:** Low — adds a warning, doesn't change `llmrouter/serve/`'s actual (broken)
behavior or `openclaw_router/`'s working behavior.

**Validation Steps:** Step 6 above.

**Validation (Milestone 1 overall):** All 6 sub-tasks' tests pass. Re-run the full test suite
(existing 8 + all new regression tests) to confirm no cross-fix interference:

```bash
pytest tests/test_plugin_system.py tests/test_openclaw_http_tool_calls.py tests/unit/ tests/regression/ -v
```

- [ ] **Commit:**

```bash
git add llmrouter/models/gmtrouter/router.py llmrouter/utils/paths.py \
  llmrouter/models/*/trainer.py llmrouter/models/__init__.py \
  configs/model_config_train/hybrid_llm.yaml llmrouter/models/routerdc/dcmodel.py \
  llmrouter/serve/__init__.py llmrouter/serve/server.py \
  docs/architecture/decisions/0001-openclaw-server-deprecation.md \
  tests/unit/test_paths.py tests/regression/
git commit -m "$(cat <<'EOF'
Fix 5 Phase 1-verified bugs and deprecate llmrouter/serve

- gmtrouter: pass model= to MetaRouter.__init__ (was missing, caused
  TypeError on every construction).
- 11 trainers: replace independently-duplicated, off-by-one project_root
  computation with a shared llmrouter/utils/paths.py helper; trained
  models now save to the canonical repo-root saved_models/ instead of
  inside the installed package. Legacy-path models are auto-migrated
  on first load with a DeprecationWarning (disable via
  LLMROUTER_DISABLE_LEGACY_MIGRATION=1).
- knnmultiroundrouter/llmmultiroundrouter: added missing exports to
  llmrouter/models/__init__.py so `from llmrouter.models import X`
  works, matching the CLI's already-working direct-import path.
- hybrid_llm: fixed example config to reference a model present in
  the example routing data.
- dcrouter: aligned tensor dtypes before the similarity matmul,
  fixing the CPU RuntimeError.
- llmrouter/serve: added a runtime DeprecationWarning pointing to
  openclaw_router (the CLI's actual, correctly-working
  implementation), plus an ADR documenting why it's deprecated-not-
  deleted and the removal plan. No behavior change to either server.

Every fix has a dedicated regression test under tests/regression/
reproducing the original failure before the fix and passing after.
EOF
)"
```

---

## Milestone 2: Test Suite Reorganization

**Files:**
- Create: `tests/unit/`, `tests/integration/`, `tests/regression/` (regression/ partially populated
  by Milestone 1 already), `tests/__init__.py`, `tests/unit/__init__.py`,
  `tests/integration/__init__.py`, `tests/regression/__init__.py`, `tests/conftest.py`,
  `docs/testing/test_matrix.md`
- Modify: `pyproject.toml` (add `[tool.pytest.ini_options]` with marker registration)
- Delete: converted standalone scripts from `tests/train_test/`/`tests/inference_test/` (only
  once their pytest replacement exists and passes)

### Task 2.1: Register pytest markers and add shared fixtures

- [ ] **Step 1: Add to `pyproject.toml`**

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
markers = [
    "unit: fast, isolated tests with no external dependencies",
    "integration: end-to-end router train/infer tests using example data",
    "regression: tests pinned to a specific previously-fixed bug",
    "gpu: requires a CUDA-capable GPU",
    "external_api: requires live API credentials (API_KEYS)",
    "gated_model: requires authenticated access to a gated HuggingFace model",
    "external_repository: requires an external sibling repository not vendored here",
    "manual: not yet automated -- requires manual verification",
]
```

- [ ] **Step 2: Add `__init__.py` to `tests/`, `tests/unit/`, `tests/integration/`,
  `tests/regression/`** (empty files — this is also part of Task 1.3's Step 5 fix for the
  collection-breaking basename collision, since giving each directory real package identity via
  `__init__.py` is the standard pytest fix for that issue).

- [ ] **Step 3: Add `tests/conftest.py`** with a shared fixture for the repo root and example-data
  paths, since many converted tests will need `configs/model_config_{train,test}/<router>.yaml`
  paths:

```python
import os
import pytest


@pytest.fixture(scope="session")
def repo_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def train_config(repo_root):
    def _get(router_name):
        return os.path.join(repo_root, "configs", "model_config_train", f"{router_name}.yaml")
    return _get


@pytest.fixture
def test_config(repo_root):
    def _get(router_name):
        return os.path.join(repo_root, "configs", "model_config_test", f"{router_name}.yaml")
    return _get
```

- [ ] **Step 4: Run the existing suite to confirm the new markers/conftest don't break anything**

```bash
pytest tests/ -v --collect-only
```

Expected: collection succeeds cleanly (no basename collision errors — confirms Task 1.3 Step 5's
deferred validation).

### Task 2.2: Convert runnable routers to `tests/integration/`

Per the user's capability-based strategy: convert every router confirmed runnable in Phase 0/1/this
phase's Milestone 1. That's `knnrouter`, `svmrouter`, `mfrouter`, `mlprouter`, `elorouter`,
`graphrouter`, `smallest_llm`, `largest_llm`, `randomrouter`, `thresholdrouter` (if its missing
config from Phase 1 gets a config added — see Milestone 1 gap note below), plus the now-fixed
`gmtrouter`, `hybrid_llm`, `dcrouter`.

- [ ] **Step 1: For each router, create `tests/integration/test_<router>_train_infer.py`**
  following one template (shown for `knnrouter`, replicate for each):

```python
import os
import pytest


@pytest.mark.integration
def test_knnrouter_train_and_infer(train_config, test_config, tmp_path, monkeypatch):
    from llmrouter.models.knnrouter.router import KNNRouter
    from llmrouter.models.knnrouter.trainer import KNNRouterTrainer

    router = KNNRouter(train_config("knnrouter"))
    trainer = KNNRouterTrainer(router=router, device="cpu")
    trainer.train()  # exercises the real training path end-to-end

    infer_router = KNNRouter(test_config("knnrouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert "model_name" in result or "predicted_llm" in result
```

Adapt per router: baseline routers (`smallest_llm`, `largest_llm`) have no trainer, so their test
only exercises `route_single`; `randomrouter`/`thresholdrouter` use their `custom_routers/` config
path instead of `configs/model_config_*`.

- [ ] **Step 2: Mark the blocked routers explicitly, don't silently omit them**

Create `tests/integration/test_blocked_routers.py`:

```python
import pytest


@pytest.mark.gated_model
def test_automix_requires_gated_model():
    pytest.skip("Requires authenticated access to meta-llama/Llama-3.2-1b (gated HF model)")


@pytest.mark.gated_model
def test_causallm_router_requires_gated_model():
    pytest.skip("Requires authenticated access to meta-llama/Llama-2-7b-hf (gated HF model)")


@pytest.mark.external_repository
def test_tsrouter_requires_sibling_repo():
    pytest.skip("Requires the external TSRouter repository cloned as a sibling directory")


@pytest.mark.gpu
def test_router_r1_requires_gpu():
    pytest.skip("Requires a CUDA-capable GPU and the router-r1 optional dependency extra")


@pytest.mark.manual
def test_personalizedrouter_not_yet_exercised():
    pytest.skip("Not yet exercised in Phase 0/1/2 -- flagged for a future deep-dive, not a known blocker")


@pytest.mark.manual
def test_llmmultiroundrouter_not_yet_exercised():
    pytest.skip("Largest class in the repo (672 LOC) -- flagged for a dedicated read/test pass")
```

- [ ] **Step 3: Run the full integration suite (default CI run excludes nothing here — all marks
  are informational, not auto-deselected, since `pytest.skip()` already handles the "don't actually
  run" part explicitly and visibly)**

```bash
pytest tests/integration/ -v
```

Expected: runnable routers PASS, blocked routers show as SKIPPED with their exact reason printed.

- [ ] **Step 4: Delete the now-superseded standalone scripts**

For every router successfully converted in Step 1, delete its corresponding
`tests/train_test/test_<router>.py` and `tests/inference_test/test_<router>.py`. Do NOT delete
scripts for routers not yet converted (the 6 in Step 2 stay as standalone scripts, since deleting
them would lose their working reproduction logic for a future phase's deep-dive).

```bash
git rm tests/train_test/test_knnrouter.py tests/inference_test/test_knnrouter.py
# ... repeat per successfully-converted router
```

### Task 2.3: Move bug-fix regression tests, confirm unit/integration/regression split is clean

- [ ] **Step 1: Confirm Milestone 1's regression tests already live under `tests/regression/`**
  (they were created there directly — no move needed, just verify).

- [ ] **Step 2: Confirm `tests/unit/test_paths.py` needs no changes** (already correctly placed).

- [ ] **Step 3: Produce the testing matrix**

Create `docs/testing/test_matrix.md`:

```markdown
# Testing Matrix

| Router | Unit | Integration | Regression | Marker | Runs in default `pytest tests/`? |
|---|---|---|---|---|---|
| knnrouter | - | Yes | - | - | Yes |
| svmrouter | - | Yes | - | - | Yes |
| mfrouter | - | Yes | - | - | Yes |
| mlprouter | - | Yes | - | - | Yes |
| elorouter | - | Yes | - | - | Yes |
| graphrouter | - | Yes | - | - | Yes |
| smallest_llm | - | Yes | - | - | Yes |
| largest_llm | - | Yes | - | - | Yes |
| randomrouter | - | Yes | - | - | Yes |
| thresholdrouter | - | Yes (if config added) | - | - | Yes |
| gmtrouter | - | Yes | Yes (constructor fix) | - | Yes |
| hybrid_llm | - | Yes | Yes (config fix) | - | Yes |
| dcrouter | - | Yes | Yes (dtype fix) | - | Yes |
| knnmultiroundrouter | - | - | Yes (import fix) | - | Yes |
| llmmultiroundrouter | - | - | Yes (import fix) | - | Yes (import test only) |
| automix | - | - | - | gated_model | Skipped (reason shown) |
| causallm_router | - | - | - | gated_model | Skipped (reason shown) |
| tsrouter | - | - | - | external_repository | Skipped (reason shown) |
| router_r1 | - | - | - | gpu | Skipped (reason shown) |
| personalizedrouter | - | - | - | manual | Skipped (reason shown) |
| llmmultiroundrouter (full behavior, not just import) | - | - | - | manual | Skipped (reason shown) |

All rows run under plain `pytest tests/` -- skips are visible in the output with their reason, not
silently excluded. Nothing requires a marker-based `-m` filter to be excluded from the default run,
since `pytest.skip()` inside the blocked tests already handles that transparently.
```

- [ ] **Step 4: Final collection + full-suite run**

```bash
pytest tests/ -v
```

Expected: all unit + integration (runnable) + regression tests PASS; blocked integration tests show
SKIPPED with reasons; the 2 pre-existing pytest files (`test_plugin_system.py`,
`test_openclaw_http_tool_calls.py`) still pass (8/8, unchanged from every prior baseline).

**Validation (Milestone 2):** `pytest tests/ -v --collect-only` succeeds with zero collection
errors (fixing the Phase 0/1-documented basename-collision issue). Full run shows a clear
pass/skip breakdown matching the testing matrix. `docs/testing/test_matrix.md` exists and is
accurate.

- [ ] **Commit:**

```bash
git add tests/ pyproject.toml docs/testing/test_matrix.md
git commit -m "$(cat <<'EOF'
Reorganize tests/ into unit/integration/regression with capability markers

Converts standalone train_test/inference_test scripts into real
pytest tests for every router confirmed runnable (10 baseline/
classical-ML/GNN routers + the 3 fixed in Milestone 1). Routers
blocked by external factors (gated HF models, missing sibling repo,
GPU requirement) get explicit pytest.mark + pytest.skip() with the
exact reason shown in output, per the user's capability-based
testing strategy -- nothing is silently omitted.

Also fixes the pytest collection failure documented in Phase 0/1
(duplicate module basenames across train_test/ and inference_test/)
by giving every tests/ subdirectory a real __init__.py.

pytest tests/ is now a single command that runs the entire suite,
where previously only 8 of ~37 files were pytest-collectible at all.
EOF
)"
```

---

## Milestone 3: Refactoring

**Files:**
- Create: `tests/unit/test_parse_size.py`, `tests/unit/test_plugin_registry_merge.py`
- Modify: `llmrouter/utils/router_helpers.py` (or similar existing utils module — confirm best fit
  during execution), `llmrouter/models/smallest_llm/router.py`, `llmrouter/models/largest_llm/
  router.py`, `llmrouter/cli/router_inference.py`, `llmrouter/cli/router_train.py`

**Note:** the "repeated trainer path logic" item from the user's Milestone 3 list is already fully
addressed by Milestone 1 Task 1.2 — not repeated here.

### Task 3.1: Deduplicate `parse_size`

- [ ] **Step 1: Write a characterization test locking down current behavior**

Create `tests/unit/test_parse_size.py`:

```python
import pytest


@pytest.mark.parametrize("size_str,expected", [
    ("7B", 7.0),
    ("13B", 13.0),
    ("512M", 0.512),
    ("1.5B", 1.5),
])
def test_parse_size_smallest_llm(size_str, expected):
    from llmrouter.models.smallest_llm.router import parse_size
    assert parse_size(size_str) == pytest.approx(expected)


@pytest.mark.parametrize("size_str,expected", [
    ("7B", 7.0),
    ("13B", 13.0),
    ("512M", 0.512),
    ("1.5B", 1.5),
])
def test_parse_size_largest_llm(size_str, expected):
    from llmrouter.models.largest_llm.router import parse_size
    assert parse_size(size_str) == pytest.approx(expected)
```

- [ ] **Step 2: Run it, confirm it passes against current (duplicated) implementations** — this
  locks down the exact current behavior before refactoring.

- [ ] **Step 3: Move `parse_size` to `llmrouter/utils/router_helpers.py`** (confirm this is the
  right existing file via `grep -l "def " llmrouter/utils/router_helpers.py` — if
  `router_helpers.py` doesn't fit thematically once inspected, use a new small
  `llmrouter/utils/size_parsing.py` instead, following the principle of one clear file per
  responsibility from the writing-plans guidance).

- [ ] **Step 4: Update both `smallest_llm/router.py` and `largest_llm/router.py`** to `from
  llmrouter.utils.router_helpers import parse_size` (or wherever it landed) instead of defining
  their own copy.

- [ ] **Step 5: Re-run the characterization test — should still pass unchanged (proves the
  refactor didn't change behavior, just location)**

```bash
pytest tests/unit/test_parse_size.py -v
```

- [ ] **Step 6: Manual smoke test**

```bash
llmrouter infer --router smallest_llm --config configs/model_config_test/smallest_llm.yaml --query "test" --route-only
llmrouter infer --router largest_llm --config configs/model_config_test/largest_llm.yaml --query "test" --route-only
```

### Task 3.2: Use `PluginRegistry.register_to_dict()` instead of duplicated inline merge logic

- [ ] **Step 1: Write a characterization test** confirming current plugin-merge behavior (that
  `randomrouter`/`thresholdrouter` end up in `ROUTER_REGISTRY` after CLI module import):

```python
# tests/unit/test_plugin_registry_merge.py
def test_plugin_routers_present_in_registry():
    from llmrouter.cli.router_inference import ROUTER_REGISTRY
    assert "randomrouter" in ROUTER_REGISTRY
    assert "thresholdrouter" in ROUTER_REGISTRY
```

- [ ] **Step 2: Run it, confirm it passes against the current inline-merge-loop implementation.**

- [ ] **Step 3: Replace the inline loop** in `llmrouter/cli/router_inference.py` (and the
  equivalent in `router_train.py`) with a call to `plugin_registry.register_to_dict(ROUTER_REGISTRY)`
  — first re-reading `PluginRegistry.register_to_dict`'s exact signature/behavior
  (`llmrouter/plugin_system.py:257-270`) to confirm it produces an identical result to the inline
  loop (it should — both do "put router class into dict, or (router, trainer) tuple for the
  training registry" — but training's registry needs the tuple form,
  inference's needs router-only, so confirm `register_to_dict` handles both cases correctly for
  each call site, or use it only where it matches exactly and leave a comment explaining if one
  call site can't use it).

- [ ] **Step 4: Re-run the characterization test — should still pass unchanged.**

```bash
pytest tests/unit/test_plugin_registry_merge.py -v
```

- [ ] **Step 5: Run the full plugin system test file (already-existing, Phase 0-verified) to
  confirm no regression**

```bash
pytest tests/test_plugin_system.py -v
```

**Validation (Milestone 3):** Both characterization tests pass before and after their respective
refactors (proving behavior preservation, not just "the code still runs"). `tests/
test_plugin_system.py` (3/3) and the parse_size smoke tests still pass.

- [ ] **Commit:**

```bash
git add llmrouter/utils/ llmrouter/models/smallest_llm/router.py llmrouter/models/largest_llm/router.py \
  llmrouter/cli/router_inference.py llmrouter/cli/router_train.py tests/unit/test_parse_size.py \
  tests/unit/test_plugin_registry_merge.py
git commit -m "$(cat <<'EOF'
Deduplicate parse_size() and plugin registry merge logic

parse_size() existed identically in both smallest_llm/router.py and
largest_llm/router.py -- moved to a shared utils location, both
routers now import it. Characterization tests confirm identical
output before and after the move.

router_inference.py/router_train.py re-implemented
PluginRegistry.register_to_dict()'s merge logic inline instead of
calling it -- now call the existing method directly. No behavior
change, confirmed via a characterization test plus the existing
plugin system test suite (still 3/3 passing).
EOF
)"
```

---

## Milestone 4: Configuration Cleanup

**Files:** TBD based on Step 1's audit findings (see below) — this milestone starts with
investigation, not a pre-committed file list, since "standardize error messages" etc. depends on
what inconsistencies are actually found.

### Task 4.1: Audit current configuration loading/validation/error-message consistency

- [ ] **Step 1: Grep every place a router reads its own YAML config beyond `MetaRouter.__init__`'s
  shared `yaml.safe_load`** (confirm `MetaRouter` is really the *only* YAML-loading path, since
  Phase 1 didn't explicitly rule out a router re-parsing its own config a second time):

```bash
grep -rln "yaml.safe_load\|yaml.load" llmrouter/models/*/router.py llmrouter/models/*/trainer.py
```

- [ ] **Step 2: Grep for inconsistent "missing config key" error messages** — compare how
  different routers handle a missing `hparam` key or missing `data_path` entry (some may raise
  `KeyError` directly, others may have a friendlier message):

```bash
grep -n "cfg\[.hparam.\]\|cfg.get(.hparam" llmrouter/models/*/router.py | head -20
```

- [ ] **Step 3: Based on Steps 1-2's actual findings** (not assumed in advance), pick the smallest
  set of concrete, low-risk standardizations that are genuinely inconsistent — e.g. if some routers
  do `cfg['hparam']['x']` (raises opaque `KeyError` on typo) and others do `cfg.get('hparam',
  {}).get('x', default)` (silently uses a default), document the inconsistency; only change code
  where a clear, low-risk improvement is possible without altering any router's actual accepted
  input shape (rule 7: preserve compatibility).

- [ ] **Step 4: If Step 3 finds genuine, fixable inconsistencies**, write a characterization test
  per change (same pattern as Milestone 3), apply the fix, confirm the test still passes.

- [ ] **Step 5: If Step 3 finds the current state is already reasonably consistent** (a legitimate
  possible outcome — Phase 1 didn't flag broad config-loading inconsistency as a top finding
  beyond the `configuration_system.md` path-resolution issue already fixed in Milestone 1),
  document that finding plainly in the Milestone 4 commit message rather than manufacturing
  changes for the sake of the milestone.

**Validation (Milestone 4):** Every change (if any) has a characterization test proving behavior
preservation. If no changes were warranted, the audit itself (documented in the commit message and
`phase2_completion_report.md`) is the deliverable.

- [ ] **Commit** (message adapts to whether changes were made or the audit concluded the current
  state is acceptable):

```bash
git add -A  # exact files depend on Step 3/4's findings
git commit -m "Configuration consistency audit (Milestone 4) -- see commit body for findings"
```

---

## Milestone 5: Performance

**Files:**
- Modify: `llmrouter/cli/router_main.py` (or `router_inference.py`, wherever `list-routers`'
  underlying implementation lives) if a safe lazy-loading fix is found.
- Create: `tests/unit/test_list_routers_performance.py` (a soft, non-flaky perf-regression check,
  not a strict timing assertion).

### Task 5.1: Investigate and address `list-routers`' import cost

- [ ] **Step 1: Confirm the exact cost source** (Phase 1's `performance_baseline.md` already
  identified it as eager router-module imports, but re-confirm with a profiling pass before
  changing anything):

```bash
python -X importtime -c "from llmrouter.cli import router_inference" 2>&1 | sort -t'|' -k2 -n -r | head -20
```

- [ ] **Step 2: Based on Step 1's actual profile**, identify whether a safe fix exists within this
  phase's "no redesign" constraint — e.g. deferring the `try/except`-guarded optional imports
  (`GraphRouter`, `CausalLMRouter`, `GMTRouter`, `PersonalizedRouter`, `RouterR1`,
  `HybridLLMRouter`) until a router is actually requested, rather than at module-import time,
  **only if** `list_routers_command` doesn't need the actual classes (just names + availability) —
  confirm by reading `list_routers_command`'s implementation before assuming this is safe.

- [ ] **Step 3: If a safe fix exists, implement it and write a regression-style timing check**
  (not a strict assertion, since CI/dev-machine speed varies — a sanity bound):

```python
# tests/unit/test_list_routers_performance.py
import subprocess
import time


def test_list_routers_completes_in_reasonable_time():
    start = time.time()
    subprocess.run(["llmrouter", "list-routers"], capture_output=True, check=True)
    elapsed = time.time() - start
    # Generous bound -- this is a regression guard against reintroducing the
    # eager-import cost, not a strict performance SLA.
    assert elapsed < 15.0, f"list-routers took {elapsed:.1f}s, investigate for regression"
```

- [ ] **Step 4: Re-measure and compare against Phase 1's baseline**

```bash
for i in 1 2 3; do /usr/bin/time -p llmrouter list-routers > /dev/null; done 2>&1 | grep real
```

- [ ] **Step 5: If Step 2 concludes no safe fix exists within this phase's constraints** (e.g. the
  import cost is fundamentally tied to the `try/except` guard pattern that Milestone 1/Phase 1
  intentionally preserved for crash-safety), document that conclusion plainly rather than forcing
  a risky change — this is a legitimate, honest outcome, not a failure to complete the milestone.

**Validation (Milestone 5):** Either a measured improvement (new median vs. Phase 1's 6.44s
baseline, both numbers reported side by side) with the regression-guard test passing, or a
documented investigation concluding no safe change exists.

- [ ] **Commit:**

```bash
git add -A
git commit -m "Investigate and address list-routers import performance (Milestone 5) -- see commit body"
```

---

## Milestone 6: Code Quality

**Files:**
- Create: `.ruff.toml` (or `[tool.ruff]` in `pyproject.toml`), `mypy.ini` (or `[tool.mypy]` in
  `pyproject.toml`)
- Modify: `pyproject.toml` (add `ruff`/`mypy` as dev-only, e.g. under a new
  `[project.optional-dependencies].dev` extra — not the base install, since these are
  development tools, not runtime dependencies), any files touched by Milestones 1-5 that have
  obvious lint/type issues.

### Task 6.1: Add and configure ruff (format + lint)

- [ ] **Step 1: Add `ruff` as a dev-only optional dependency** in `pyproject.toml`:

```toml
[project.optional-dependencies]
dev = ["ruff>=0.6", "mypy>=1.10"]
```

- [ ] **Step 2: Install and add a minimal, non-disruptive config**

```bash
pip install ruff mypy
```

```toml
[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
# Start conservative -- this is an existing codebase with its own style,
# not a greenfield project. Expand this list in a future phase once the
# codebase has adapted, rather than enabling everything at once.
select = ["E", "F", "W"]
```

- [ ] **Step 3: Run `ruff check` across the repo, review the findings** (do not blindly
  auto-fix — read the diff):

```bash
ruff check llmrouter/ custom_routers/ custom_tasks/ scripts/ tests/ openclaw_router/
```

- [ ] **Step 4: Apply `ruff format` and `ruff check --fix` ONLY to files this phase already
  touched** (Milestones 1, 3, 5's changed files) — reformatting the entire untouched codebase in
  this phase would balloon the diff far beyond "stabilization" scope and make `git blame`
  significantly less useful for unrelated history. Running the formatter repo-wide is an explicit
  candidate for a dedicated future phase, not silently done here.

```bash
git diff --name-only 8efc75e -- '*.py' | xargs ruff format
git diff --name-only 8efc75e -- '*.py' | xargs ruff check --fix
```

- [ ] **Step 5: Re-run the full test suite** to confirm formatting/lint fixes didn't change
  behavior:

```bash
pytest tests/ -v
```

### Task 6.2: Add mypy in lenient/report mode

- [ ] **Step 1: Add a minimal, lenient config**

```toml
[tool.mypy]
python_version = "3.10"
ignore_missing_imports = true
# Lenient: this codebase has near-zero existing type hints. Full strict
# mode is out of scope for a stabilization phase -- report mode only,
# fixing what's touched, not a full-codebase type-hint retrofit.
check_untyped_defs = false
disallow_untyped_defs = false
```

- [ ] **Step 2: Run mypy, review the report**

```bash
mypy llmrouter/utils/paths.py llmrouter/models/gmtrouter/router.py llmrouter/models/routerdc/dcmodel.py
```

(Scoped to Milestone 1's new/changed files first, since those are new code this phase wrote and
should be clean; a full-repo mypy report is informational only, not a fix target.)

- [ ] **Step 3: Fix any genuine type errors in Milestone 1-5's new/changed code** (e.g.
  `llmrouter/utils/paths.py`'s functions should already have clean type hints — verify and adjust
  the file if mypy finds anything actually wrong, as opposed to just "no hints present" on
  pre-existing code).

- [ ] **Step 4: Improve docstrings on new code from this phase** — confirm every new function in
  `llmrouter/utils/paths.py` has a clear docstring (already written that way in Milestone 1, but
  double check here as this milestone's explicit checkpoint).

**Validation (Milestone 6):** `ruff check` and `ruff format --check` pass clean on every file this
phase touched. `mypy` run against this phase's new files reports no genuine type errors. Full test
suite still passes (Step 5 above).

- [ ] **Commit:**

```bash
git add pyproject.toml llmrouter/ tests/  # exact scope = files touched by ruff format/fix
git commit -m "$(cat <<'EOF'
Add ruff (lint+format) and mypy (lenient) as dev tooling

Applied to files this phase already touched (Milestones 1, 3, 5) --
not a repo-wide reformat, which would balloon this stabilization
phase's diff far beyond its actual scope. Both tools added as
optional dev dependencies (pyproject.toml [project.optional-
dependencies].dev), not base install requirements.
EOF
)"
```

---

## Milestone 7: Documentation

**Files:**
- Modify: every `docs/architecture/*.md` file whose claims Milestones 1-6 changed (primarily
  `configuration_system.md`, `router_pipeline.md`'s gmtrouter/hybrid_llm/dcrouter/multi-round
  entries, `high_level.md`'s duplication section, `class_relationships.md`, `dependency_graph.md`'s
  hotspot list, `phase2_recommendations.md` — mark completed items)
- Create: `docs/architecture/phase2_completion_report.md`

### Task 7.1: Update architecture docs to reflect Phase 2 changes

- [ ] **Step 1: `configuration_system.md`** — update the "Mechanism 2 (buggy)" section to note it's
  now fixed via `llmrouter/utils/paths.py`, with a pointer to the migration behavior; keep the
  original bug description intact (as historical record of what was found and why), append a
  "**Resolved in Phase 2**" note rather than deleting the original analysis.

- [ ] **Step 2: `router_pipeline.md`** — update the `gmtrouter`, `hybrid_llm`, `dcrouter`,
  `knnmultiroundrouter` entries' "Limitations" fields from "verified broken" to "fixed in Phase 2,
  see [commit hash]" while preserving the original root-cause description (same
  append-don't-delete principle).

- [ ] **Step 3: `high_level.md`** — update the `llmrouter/serve` duplication section to note the
  Phase 2 deprecation warning and link the new ADR.

- [ ] **Step 4: `class_relationships.md`** — update the `GMTRouter` contract-violation example to
  note it's fixed, keeping the explanation of *why* it was a bug (still educational for
  understanding the `MetaRouter` contract).

- [ ] **Step 5: `dependency_graph.md`** — re-run `scripts/repo_metrics.py` and update the hotspot
  section if Milestone 3's refactoring changed any of the largest-modules rankings.

- [ ] **Step 6: `phase2_recommendations.md`** (from Phase 1) — mark each of the 13 items with
  its Phase 2 disposition (fixed / partially addressed / deferred to Phase 3, with reference to
  the relevant Phase 2 milestone).

### Task 7.2: Write `phase2_completion_report.md`

- [ ] **Step 1: Re-run the full validation sweep** (mirroring Phase 1's Milestone 9):

```bash
pytest tests/ -v
python scripts/repo_metrics.py
git diff <phase-2-start-commit> --stat  # confirm scope matches what's documented
```

- [ ] **Step 2: Write the report**, covering (per the user's required deliverable list): Bugs
  Fixed (6, each with root cause/files/risk/validation, cross-referenced to Milestone 1's tasks),
  Refactorings (parse_size, registry merge, cross-referenced to Milestone 3), Performance
  Improvements (Milestone 5's before/after numbers), Test Coverage Improvements (before: 8
  pytest-collectible + 29 standalone scripts; after: full counts from the new `tests/unit/
  integration/regression/` structure, from `docs/testing/test_matrix.md`), Remaining Technical
  Debt (anything Milestone 4/5 investigated but didn't change, plus the `llmrouter/serve` deletion
  still pending for Phase 3+, plus the 6 routers still not integration-tested), Phase 3
  Recommendations (updated version of Phase 1's `phase2_recommendations.md`, now reflecting what's
  actually left).

**Validation (Milestone 7):** All architecture docs updated (no doc contradicts the post-Phase-2
codebase state). `phase2_completion_report.md` exists, covers every required section, and every
claim in it is checkable against an actual Milestone 1-6 commit.

- [ ] **Commit:**

```bash
git add docs/
git commit -m "Update architecture docs for Phase 2 changes; add phase2_completion_report.md"
```

---

## Final Validation (Before Reporting Phase 2 Complete)

- [ ] Full regression suite passes: `pytest tests/ -v` — zero failures, documented skip reasons
  for blocked routers only.
- [ ] No existing functionality regressed: re-run the exact Milestone 0 baseline commands
  (`list-routers`, `train --router knnrouter`, `infer --router knnrouter --route-only`) and diff
  against Milestone 0's recorded baseline.
- [ ] Performance measurements updated: `performance_baseline.md`-equivalent numbers from
  Milestone 5, compared side by side with Phase 1's original baseline.
- [ ] Documentation synchronized: Milestone 7 complete.
- [ ] All fixes tested: every Milestone 1 task's regression test passes.
- [ ] Git history clean: one commit per milestone (7 commits total for M1-M7, matching rule 10),
  each with a descriptive message per this plan's exact commit messages above.

## Plan Self-Review

**Spec coverage:** Every rule (1-11) and every milestone (0-7) from the user's Phase 2 prompt maps
to a task above — see the Deliverable-to-Rule Coverage Map at the top. All 4 AskUserQuestion
answers (migration-based path fix, controlled serve deprecation with ADR, capability-based test
markers, inline execution) are implemented exactly as specified, not simplified.

**Placeholder scan:** Every fix task specifies the exact current buggy code, the exact fix pattern,
and exact test code. Milestone 4 and 5 are intentionally open-ended in their *specific* file list
(since their scope depends on an audit/profile this plan can't pre-determine the results of), but
both specify the exact investigative commands and exact decision criteria for what counts as
in-scope vs. out-of-scope — this is the same "concrete investigation, not vague scope" pattern used
successfully in Phase 1's plan for documentation tasks whose prose couldn't be pre-written.

**Type/name consistency:** `resolve_model_path`, `get_project_root`, `get_legacy_project_root` are
used identically across Task 1.2's helper definition, its unit tests, and the 11 trainer-update
instructions. `LLMROUTER_DISABLE_LEGACY_MIGRATION` is spelled identically everywhere it appears
(helper code, tests, ADR, ready for the completion report).

---

## Execution

Per the user's explicit instruction: **inline execution**, matching Phase 1. Proceeding directly
per `superpowers:executing-plans` upon approval — milestones execute sequentially (M0 → M7), each
validated and committed before the next begins, matching rule 10 and the "stop after Phase 2, wait
for approval" instruction at the very end.
