# Plugin Architecture

See `high_level.md` for the verification-marker legend.

## Why a Plugin System

**[source, stated directly]** `llmrouter/plugin_system.py`'s module docstring states the goal
plainly: "provides a plugin discovery and registration system that allows users to add custom
router implementations without modifying the core codebase." This is one of the few places in the
repo where the design rationale is stated explicitly rather than needing to be inferred.

## Discovery Mechanism

`discover_and_register_plugins()` [source: `llmrouter/plugin_system.py:293-332`] scans, in order:

1. `./custom_routers/` — relative to the current working directory, only if it exists
   (`os.path.exists("custom_routers")`, line 315). **This means discovery is CWD-dependent**: run
   `llmrouter` from a directory without a `custom_routers/` subfolder and this source is silently
   skipped.
2. `~/.llmrouter/plugins/` — a fixed user-home location, only if it exists.
3. Every path in the colon-separated `$LLMROUTER_PLUGINS` environment variable, unconditionally
   (no existence check before adding to the scan list, unlike sources 1 and 2 — `discover_plugins`
   itself handles a missing directory gracefully with a warning, line 66-69).

For each directory, `PluginRegistry.discover_plugins()` iterates immediate, non-underscore-prefixed
subdirectories (line 87-89) and calls `_load_router_from_directory` per subdirectory.

`_import_router_class` [source: lines 132-202] tries three strategies in order, stopping at the
first success: (1) execute `<plugin>/__init__.py` and look for any class whose name ends in
`Router` and doesn't start with `Meta`; (2) same search inside `router.py`; (3) same search inside
`model.py`. Each strategy uses `importlib.util.spec_from_file_location` +
`exec_module` — direct file-path loading, not a normal package import — which is why plugin
directories don't need to be on `sys.path` beforehand (discovery itself inserts the plugin
directory into `sys.path`, line 78-80, but that's for the plugin's *own* internal imports to work,
not for the discovery mechanism itself).

`_validate_router_class` [source: lines 238-255] is intentionally shallow: it only checks that the
discovered class has `route_single` and `route_batch` attributes (`hasattr`, not "is callable" or
"matches `MetaRouter`'s exact signature," and definitely not "actually extends `MetaRouter`"). A
duck-typed class with those two method names, unrelated to `MetaRouter`, would pass validation.

## Registration

Confirmed by reading `llmrouter/cli/router_inference.py:29-139` and
`llmrouter/cli/router_train.py` end to end — **registration is not centralized in
`plugin_system.py`**. `PluginRegistry.register_to_dict()` (line 257-270) exists as a public method
for merging discovered routers into an arbitrary dict, but `router_inference.py` doesn't call it —
it re-implements the same merge logic inline instead (lines 131-139):

```python
# llmrouter/cli/router_inference.py:125-139 (paraphrased structure, not verbatim)
plugin_registry = discover_and_register_plugins(verbose=False)
for router_name, router_class in plugin_registry.discovered_routers.items():
    if isinstance(router_class, tuple):
        ROUTER_REGISTRY[router_name] = router_class[0]
    else:
        ROUTER_REGISTRY[router_name] = router_class
```

`ROUTER_REGISTRY` itself is a plain module-level `dict` at `router_inference.py:63`, seeded with
11 always-available routers (the ones with no optional/heavy dependencies), then conditionally
extended with 6 more (`hybrid_llm`, `graphrouter`, `causallm_router`, `gmtrouter`,
`personalizedrouter`, `router_r1`) only if their import succeeded — see "The `try/except`
Import-Guard Pattern" below — and finally extended again with whatever the plugin scan found.
`router_train.py` follows the same three-layer structure independently for
`ROUTER_TRAINER_REGISTRY`, with its own separate `UNSUPPORTED_ROUTERS` dict.

## Sequence Diagram: Plugin Loading

```mermaid
sequenceDiagram
    participant User as llmrouter CLI invocation
    participant Main as router_inference.py (module load)
    participant PS as plugin_system.discover_and_register_plugins
    participant Reg as PluginRegistry
    participant FS as Filesystem (custom_routers/, ~/.llmrouter/plugins/, $LLMROUTER_PLUGINS)

    User->>Main: import llmrouter.cli.router_inference
    Main->>Main: build ROUTER_REGISTRY from hardcoded + optional imports
    Main->>PS: discover_and_register_plugins(verbose=False)
    PS->>FS: check ./custom_routers/ exists?
    FS-->>PS: yes/no
    PS->>FS: check ~/.llmrouter/plugins/ exists?
    FS-->>PS: yes/no
    PS->>PS: read $LLMROUTER_PLUGINS env var
    loop each resolved plugin_dir
        PS->>Reg: discover_plugins(plugin_dir)
        loop each subdirectory
            Reg->>Reg: _import_router_class (try __init__.py, router.py, model.py)
            Reg->>Reg: _import_trainer_class (try trainer.py)
            Reg->>Reg: _validate_router_class (hasattr route_single/route_batch)
            Reg->>Reg: discovered_routers[name] = (router_class, trainer_class)
        end
    end
    PS-->>Main: PluginRegistry instance
    Main->>Main: merge plugin_registry.discovered_routers into ROUTER_REGISTRY
```

## The `try/except` Import-Guard Pattern

**[source]** `llmrouter/models/__init__.py` wraps several routers' imports individually:

```python
try:
    from .graphrouter import GraphRouter
    from .graphrouter import GraphTrainer
except Exception:
    GraphRouter = None
    GraphTrainer = None
```

(Same pattern for `causallm_router`, `router_r1`, `gmtrouter`, `personalizedrouter`, `tsrouter`.)

**Problem this solves:** these routers depend on heavier/optional packages (`torch-geometric` for
GNN-based ones, `vllm`/gated HF models for `router_r1`/`causallm_router`). Without the guard, one
router's missing optional dependency would raise `ImportError` at `import llmrouter` time and break
every router, including the 12 with no special requirements.

**What it costs:** the failure becomes silent and delayed. `GraphRouter = None` doesn't fail until
something actually tries to use `GraphRouter` — and by then, the original `ImportError`'s message
(which dependency was missing, and why) has been discarded (`except Exception` catches everything
and stores no detail). `router_inference.py`'s `if GraphRouter is not None:` guard (line 83) means
a broken optional import silently produces "router not available," indistinguishable from "this
router was never built." **[inference]** No verbose/logging path surfaces *why* a router didn't
load unless a developer manually re-runs the import outside the `try/except` to see the real
error — this is a real debuggability cost, not just a style preference.

## Known Gap: Two Divergent Router-Loading Paths (Fixed in Phase 2)

**[source, both paths confirmed]** `KNNMultiRoundRouter` and `LLMMultiRoundRouter` were the
clearest evidence that this repo had **two parallel, inconsistent ways to load a built-in
router**:

- **Path A — package export** (`from llmrouter.models import X`): `llmrouter/models/__init__.py`
  never imported either multi-round router at all — not even inside a `try/except` guard. Confirmed
  by reading the full file in Milestone 2's `class_relationships.md` prep and re-confirmed here:
  there was no `from .knnmultiroundrouter import ...` line anywhere in `__init__.py`.
- **Path B — direct submodule import** (`from llmrouter.models.knnmultiroundrouter import X`):
  both `router_inference.py:46-47` and `router_train.py:44-45` import these two routers directly
  from their submodules, bypassing `llmrouter/models/__init__.py` entirely.

**Consequence, runtime-verified in Phase 0**: `llmrouter infer --router knnmultiroundrouter ...`
worked fine (goes through Path B, which the CLI uses). `from llmrouter.models import
KNNMultiRoundRouter` — exactly what `tests/train_test/test_knnmultiroundrouter.py` and
`tests/inference_test/{test_knnmultiroundrouter,test_llmmultiroundrouter}.py` do — raised
`ImportError`, and additionally broke `pytest tests/` collection for their entire parent
directory (pytest tries to import the file to collect it, hits the `ImportError`, and aborts
collection for every file in that run — confirmed in Phase 0).

**Fixed in Phase 2**: added `try/except`-guarded exports for both routers to
`llmrouter/models/__init__.py`, matching the pattern already used for the other optional routers
(`GraphRouter`, `CausalLMRouter`, etc.). Both loading paths now agree — this section is preserved
as the historical record of the finding, not removed, per the documentation-correction practice
established across this phase.

This isn't a plugin-system bug per se (the plugin system itself works correctly, per
`tests/test_plugin_system.py`'s 3/3 passing tests) — it's an inconsistency in how the **built-in**
router package chose to export two specific routers, which happens to rhyme with the plugin
system's "there are multiple ways to make a router available" theme closely enough to document
here rather than split across two unrelated docs.

## Design Tradeoffs

- Duck-typed validation (`hasattr` on two method names) makes the plugin system permissive and easy
  to satisfy, at the cost of not catching a broken/incompatible plugin until it's actually invoked.
- CWD-dependent default discovery (`./custom_routers/`) matches the README's "run from the repo
  root" usage pattern but would silently discover nothing if `llmrouter` is invoked from elsewhere
  without `$LLMROUTER_PLUGINS` set.

## Limitations

- No plugin versioning, no conflict resolution beyond "last discovered directory wins" (later
  entries in `plugin_dirs` overwrite earlier ones with the same lowercased name, since
  `discovered_routers` is a plain dict keyed by name — confirmed at
  `plugin_system.py:42,122`).
- `_import_trainer_class`'s and `_import_router_class`'s broad `except (ImportError,
  AttributeError): pass` (lines 163-164, 181-182, 199-200, 233-234) means a plugin with a genuine
  syntax error or a bug unrelated to import mechanics could fail silently rather than surfacing a
  clear error to the plugin author, unless `verbose=True` is set (it's `False` by default in every
  CLI call site found).

## Future Refactoring Opportunities

- Route `KNNMultiRoundRouter`/`LLMMultiRoundRouter` through `llmrouter/models/__init__.py` (guarded
  by `try/except` like the other optional routers) so there's exactly one loading path for every
  built-in router, matching the other 18. **Fixed in Phase 2.**
- ~~Have `router_inference.py` call `PluginRegistry.register_to_dict()` instead of re-implementing
  the same merge loop inline — pure DRY cleanup, no behavior change.~~ **Correction (Phase 2): this
  recommendation was wrong.** Investigation (Milestone 3, characterization tests in
  `tests/unit/test_plugin_registry_merge.py`) found `register_to_dict()`'s semantics don't actually
  match either real consumer: it stores a bare router class when a plugin has no trainer and a
  `(router_class, trainer_class)` tuple when it does, but `router_inference.py`'s `ROUTER_REGISTRY`
  always wants a bare class regardless of trainer presence, while `router_train.py`'s
  `ROUTER_TRAINER_REGISTRY` wants a tuple only when a trainer exists and otherwise routes the
  router into a *different* dict (`UNSUPPORTED_ROUTERS`) entirely, not into itself as a bare class.
  Neither inline loop is actually replaceable by `register_to_dict()` without changing behavior.
  Phase 1's "pure DRY cleanup, no behavior change" characterization was incorrect — it was a
  reasonable-looking suggestion made without tracing `register_to_dict()`'s actual body against
  both call sites' actual registry semantics. Both inline loops are left as-is; `register_to_dict()`
  itself appears to be unused dead code in its current form (matches neither consumer), which is a
  separate, smaller finding for a future phase to consider (fix its semantics to be configurable,
  or remove it) rather than something Phase 2 changes, since neither action was part of this
  phase's approved scope.
- Preserve and optionally log the original exception in the `try/except Exception` import guards
  (e.g. `except Exception as e: GraphRouter = None; _GRAPH_IMPORT_ERROR = e`) so a user can
  diagnose *why* an optional router didn't load without re-running the import by hand.
