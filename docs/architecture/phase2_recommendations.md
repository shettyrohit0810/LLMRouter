# Phase 2 Recommendations

Every item below traces to a specific finding already documented in a Milestone 2-8 doc (linked by
filename) — nothing here is a new claim introduced at report-writing time. Effort is S(mall,
under an hour) / M(edium, a focused session) / L(arge, multi-session); Risk is the chance a fix
introduces a regression elsewhere; Impact is what fixing it buys.

**Phase 2 disposition summary** (see `phase2_completion_report.md` for full detail): items 1, 3, 4,
6, 7, 11 fixed; item 8 addressed via controlled deprecation rather than fix-or-delete; item 2's
root cause was corrected during investigation and fixed differently than originally described;
item 10 substantially advanced (10 of ~19 previously-untested routers now have real pytest
coverage); items 5, 9, 12, 13 remain open for Phase 3 — each was a real, valid finding, just not
in Phase 2's approved Milestone 1 fix list or otherwise out of this phase's scope.

## Immediate Fixes

Small, low-risk, high-confidence — each has a root cause traced to an exact source line.

1. **✅ FIXED (Phase 2 Milestone 1).** Fix `GMTRouter.__init__` missing `model=`
   (`class_relationships.md`, `router_pipeline.md`'s gmtrouter entry). Passed a placeholder
   `nn.Identity()` as `model=` to `super().__init__()` (matching `TSRouter`'s existing lazy-model
   pattern, not `GMTRouterModel` directly as originally guessed here — the real model is built
   later, once graph data is available). Regression test:
   `tests/regression/test_gmtrouter_construction.py`.

2. **✅ FIXED (Phase 2 Milestone 1) — root cause corrected during investigation.** The original
   description above ("shipped config's `hparam.large` references a model absent from the
   example data") turned out to be wrong: there is no `hparam.large` YAML key.
   `_resolve_small_large()` computes small/large dynamically from `llm_data`'s size field, with no
   check that the picked model has recorded routing data. Fixed by filtering to models with data
   before picking by size. See `router_pipeline.md`'s corrected hybrid_llm entry for the full
   trace.

3. **✅ FIXED (Phase 2 Milestone 1).** Added the missing export for
   `KNNMultiRoundRouter`/`LLMMultiRoundRouter` to `llmrouter/models/__init__.py`, guarded by
   `try/except` like the other optional routers. Regression test:
   `tests/regression/test_multiround_router_imports.py`.

4. **✅ FIXED (Phase 2 Milestone 2).** Added `__init__.py` to `tests/train_test/`,
   `tests/inference_test/`, and every new `tests/` subdirectory. `pytest tests/` now runs the
   entire suite as one command.

5. **Not fixed — deferred to Phase 3.** `custom_routers/thresholdrouter/config.yaml` is still
   missing. This wasn't in Phase 2's approved Milestone 1 fix list (the user's examples list named
   6 specific items; this wasn't one of them), so per this phase's scope rule it was documented,
   not fixed: `tests/integration/test_blocked_routers.py::test_thresholdrouter_missing_example_config`
   skips with this exact reason, keeping it visible rather than silently absent.

## Medium-Priority Improvements

Require more investigation or touch more than one file, but are well-scoped.

6. **✅ FIXED (Phase 2 Milestone 1).** Fixed `dcrouter`'s CPU dtype crash by promoting both
   tensors to their common (higher-precision) dtype via `torch.promote_types` before the matmul in
   `compute_similarity`, rather than truncating the trainable embeddings to fp16. Primary
   regression test is a fast (<1s) unit test exercising `compute_similarity` directly with
   synthetic mismatched-dtype tensors; a lightweight integration test uses a tiny fake backbone
   (see `tests/regression/test_dcrouter_dtype.py`'s docstring for the isolation history — an
   initial full-size attempt exceeded 10 minutes on CPU).

7. **✅ FIXED (Phase 2 Milestone 1) — scope extended beyond the original description.**
   Consolidated the 11-trainer `project_root` bug into `llmrouter/utils/paths.py`'s
   `resolve_model_path()`. Investigation found the identical bug also independently existed in
   each of the 11 routers' own `router.py` (load-path resolution), not just their `trainer.py`
   (save-path resolution) as originally scoped here — both were fixed together as one unit. Also
   implemented the migration-based backward-compatibility approach (auto-migrate models found at
   the legacy path, with a `DeprecationWarning` and a `LLMROUTER_DISABLE_LEGACY_MIGRATION` opt-out)
   rather than a hard breaking change, per explicit instruction during Phase 2 planning.

8. **✅ ADDRESSED (Phase 2 Milestone 1) — via controlled deprecation, not fix-or-delete.**
   `llmrouter/serve/`'s `create_app`/`run_server` now emit a `DeprecationWarning` pointing to
   `openclaw_router` on every call. The underlying `RouterAdapter` bug itself is unchanged (still
   only loads `custom_routers/*`) — per explicit instruction, Phase 2 did not delete or rewrite it,
   to preserve backward compatibility for any external code importing `llmrouter.serve` directly.
   See `docs/architecture/decisions/0001-openclaw-server-deprecation.md` for the removal plan
   (Phase 3+).

9. **Not fixed — deferred to Phase 3.** Preserving the discarded exception in
   `llmrouter/models/__init__.py`'s `try/except` guards wasn't in Phase 2's approved Milestone 1
   fix list. Still open.

## Long-Term Redesign Opportunities

Larger scope, best planned as their own phase(s) rather than folded into quick fixes.

10. **🔶 SUBSTANTIALLY ADVANCED (Phase 2 Milestone 2), not fully complete.** Converted every
    router confirmed runnable (10 routers: 5 classical-ML + graphrouter + smallest/largest_llm +
    randomrouter + hybrid_llm) into real `tests/integration/` pytest tests, deleted their
    now-superseded standalone scripts, and added explicit `pytest.skip()` placeholders (with exact
    reasons) for every blocked/not-yet-exercised router so nothing is silently omitted. `pytest
    tests/` now runs as one command (35→50 passing tests across Milestones 2-6). Still open for
    Phase 3: `personalizedrouter`, `llmmultiroundrouter`/`knnmultiroundrouter`'s full behavior (only
    their imports are tested), and the gated-model/GPU/external-repo-blocked routers remain
    untested pending those external prerequisites.

11. **✅ FIXED (Phase 2 Milestone 5) — via a more precise mechanism than originally guessed here.**
    `python -X importtime` profiling found the cost was not "importing every router class" broadly,
    but three specific module-level imports of `transformers`/`litellm` in
    `llmrouter/utils/embeddings.py`, `llmrouter/utils/api_calling.py`, and
    `llmrouter/models/automix/data_pipeline.py`, each already used inside an existing lazy-init
    function but imported at module level anyway. Deferred each import into its consuming
    function. Measured: 6.44s → 4.71s median (~27% faster). See
    `performance_baseline.md`'s Phase 2 update for the full before/after.

12. **Not fixed — deferred to Phase 3.** The deep-dive on `llmmultiroundrouter`,
    `personalizedrouter`, and `router_r1` wasn't in Phase 2's approved scope (bug-fixing/
    stabilization, not new investigation). Still open, and still recommended.

13. **Not fixed — deferred to Phase 3.** Documenting external prerequisites in the README wasn't
    in Phase 2's approved Milestone 1 fix list. Still open. (Note: this Phase 1 doc's own findings
    — e.g. `tsrouter`'s sibling-repo requirement, the gated-model routers — are already documented
    in `router_pipeline.md` and `tests/integration/test_blocked_routers.py`'s skip reasons; what's
    still missing is surfacing these in the project's actual README for a first-time user.)
