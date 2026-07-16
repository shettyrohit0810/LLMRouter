# Phase 1 — Complete Architecture Analysis & Reverse Engineering (Design)

Status: Approved by user, 2026-07-15. Governed by the standing "Global Engineering Contract"
(see conversation context — not yet a checked-in file; the phase reports serve as the durable
record).

## 1. Objective

Fully understand and document the existing LLMRouter architecture before any Phase 2+
implementation work begins. **No LLMRouter implementation code is modified in this phase.** The
only new code permitted is a standalone metrics tool (`scripts/repo_metrics.py`) that reads the
repo but does not touch it.

## 2. Scope Constraints

- Zero changes to anything under `llmrouter/`, `custom_routers/`, `custom_tasks/`, `configs/`,
  `tests/`, `openclaw_router/`, `ComfyUI/`, `notebooks/`, `data/` (source/config/test code).
- The only new file that is "code" rather than documentation is `scripts/repo_metrics.py`.
- Everything else produced this phase lives under `docs/`.
- Final diff for this phase = new files under `docs/` + `scripts/repo_metrics.py` + this spec
  file. No existing file's *behavior* changes (editing `.gitignore` again, if needed, is the only
  plausible exception, and isn't currently expected).

## 3. Methodology

1. **Graph-assisted discovery first.** Use the `code-review-graph` MCP tools (per this project's
   `CLAUDE.md`) to build/refresh the graph for the LLMRouter checkout, then use
   `query_graph` (callers_of / callees_of / imports_of / tests_for), `get_architecture_overview`,
   `list_communities`, `get_hub_nodes`, `get_bridge_nodes`, and `semantic_search_nodes` to map
   structure quickly and cheaply.
2. **Source validation second.** The graph tells us *what imports what*; it does not tell us *why*
   or *what actually happens at runtime*. Every nontrivial architectural claim (e.g. "the plugin
   system discovers routers by X mechanism," "training data flows through Y transform") must be
   confirmed by reading the actual implementation, not inferred from import edges alone.
3. **Fact vs. inference labeling.** Where the rationale for a design decision isn't stated in code,
   comments, commit messages, or docs, the documentation explicitly marks it as an inference
   (e.g. "Likely reason (inferred): ...") rather than asserting it as established fact.

## 4. Deliverables

### 4.1 Architecture docs (`docs/architecture/`)

All 13 files from the Phase 1 task, each covering **why it exists, how it works, responsibilities,
design tradeoffs, limitations, and future refactoring opportunities** for every major subsystem it
covers — not a restatement of what the code does:

- `high_level.md` — system purpose, top-level architecture, major subsystems and how they relate.
- `component_diagram.md` — per-directory breakdown: purpose / main classes / dependencies / entry
  points / responsibilities / refactor opportunities, plus a Mermaid component diagram.
- `directory_structure.md` — annotated directory tree (superset of the Phase 0 version, deeper and
  with rationale per directory).
- `router_pipeline.md` — general router lifecycle (plugin discovery → registry → instantiation →
  train/infer), a Mermaid sequence diagram for CLI execution, and the full per-router
  documentation table (§4.3).
- `training_pipeline.md` — end-to-end training flow, Mermaid sequence diagram for training.
- `inference_pipeline.md` — end-to-end inference flow (route-only and full API-calling paths),
  Mermaid sequence diagram for inference and for the API-calling step.
- `plugin_architecture.md` — plugin discovery/registration mechanism, Mermaid sequence diagram for
  plugin loading, tradeoffs of the current discovery approach (dirs scanned, `try/except` import
  guards seen in `llmrouter/models/__init__.py`, etc.).
- `configuration_system.md` — YAML config schema/conventions, the package-relative path resolution
  behavior flagged in the Phase 0 report (known issue #7), how train/test configs pair up.
- `data_generation_pipeline.md` — the 3-step data generation pipeline (query extraction → LLM
  embeddings → API calling/evaluation), Mermaid sequence diagram.
- `evaluation_pipeline.md` — metric registration system, how task→metric resolution works.
- `dependency_graph.md` — Mermaid dependency graph between modules/subpackages, cross-referenced
  with `docs/metrics/repository_metrics.md` for the raw counts, and the hotspot analysis (§4.5).
- `class_relationships.md` — key class hierarchies (`MetaRouter`/`BaseTrainer` and subclasses),
  Mermaid class diagram.
- `request_lifecycle.md` — CLI execution sequence diagram end-to-end (`llmrouter <cmd>` →
  argparse → registry lookup → router/trainer construction → execution → output), tying the other
  sequence diagrams together.

### 4.2 Architecture decisions

- `docs/architecture/architecture_decisions.md` — key decisions evident in the codebase (plugin
  system design, config-relative-to-package-install convention, registry-based router lookup,
  YAML-driven configuration, editable-install-based path resolution, etc.), each with: decision,
  context/tradeoff, constraints it creates, and a recommendation (keep / revisit / fix) for future
  phases. Inferred rationale explicitly marked as such per §3.

### 4.3 Router documentation

Every router inference-registered by `llmrouter list-routers` (25 routers, following the Phase 0
enumeration) documented in `router_pipeline.md` using one fixed template per router:

Purpose · Algorithm · Training Flow · Inference Flow · Inputs · Outputs · Configuration ·
Dependencies · Complexity · Advantages · Limitations · Potential Improvements

For routers already known from Phase 0 to be broken or blocked (dcrouter, hybrid_llm, gmtrouter,
tsrouter, automix_router, causallm_router, router_r1, the two multi-round routers), the
"Limitations" field records the concrete Phase 0 finding rather than a generic caveat.

### 4.4 Metrics tooling

`scripts/repo_metrics.py` — standalone, rerunnable, no side effects on the analyzed repo. Walks
the repo (excluding `.venv/`, `__pycache__/`, `.git/`, generated `docs/metrics/` output) and
computes, via `ast` + line counting:

- Total source files, total Python files, total lines of code (code vs. blank/comment where
  cheaply derivable)
- Class count, function count (module-level + methods, counted distinctly)
- Largest modules (by LOC), largest classes (by LOC), largest functions (by LOC) — top 10 each
- External dependencies (parsed from `pyproject.toml`)
- Router count (from the plugin registry / `llmrouter/models/` subpackage count)
- CLI command count (from `llmrouter/cli/router_main.py` subparsers)
- Configuration file count (`configs/**/*.yaml` + custom router configs)
- Test count (pytest-collectible tests, distinct from the non-pytest standalone scripts — both
  counted, labeled separately per the Phase 0 finding that most of `tests/` isn't pytest-style)

Outputs:
- `docs/metrics/repository_metrics.json` — machine-readable, stable schema for future-phase diffing
- `docs/metrics/repository_metrics.md` — human-readable rendering of the same data

Script is linted (ruff/flake8, whichever is already implied by repo convention — none is
configured, so a plain `python -m py_compile` + `ruff check` if available, else skip silently and
note it) since it's the one piece of code this phase introduces.

### 4.5 Hotspot analysis

Within `dependency_graph.md`: most-coupled modules, most-imported modules, dependency hubs (via
`get_hub_nodes_tool`/`get_bridge_nodes_tool` from the code graph, cross-checked against a manual
import count), and a short list of refactoring candidates with justification.

### 4.6 Performance baseline

New section in `docs/architecture/performance_baseline.md` (implicitly required by task item 7;
folded in as its own file since none of the 13 named docs is a clean fit) recording wall-clock
timings on this machine (Python 3.10.20, macOS arm64, CPU-only, `.venv` from Phase 0) for:

- CLI cold start (`llmrouter --help`)
- Plugin loading (`llmrouter list-routers`, isolates discovery/registration cost)
- Training (knnrouter, as the representative fast/lightweight router — chosen because Phase 0
  already validated it trains cleanly and quickly; noted as non-representative of GNN/neural
  routers like graphrouter, which are also timed for contrast)
- Inference, route-only (knnrouter)
- Inference, full path up to the API-call boundary (knnrouter, expected to fail fast on missing
  `API_KEYS` — timing captures routing overhead, not network latency)

Each measurement taken as a best-of-3 wall-clock run via `time`, explicitly labeled as a baseline
on one specific machine/config, not a general performance claim.

### 4.7 Documentation validation

Before declaring Phase 1 complete:
- Every Mermaid block is checked for valid syntax (rendered mentally / structurally reviewed;
  no external renderer is invoked automatically, so this is a manual syntax check per diagram).
- Every relative markdown link between the new docs is verified to resolve to a real file/anchor.
- `python scripts/repo_metrics.py` is executed and confirmed to exit 0 and produce both output
  files.
- No dangling references (e.g. a doc promising a diagram that isn't there).

### 4.8 Phase 2 recommendations

`docs/architecture/phase2_recommendations.md` — immediate fixes (the 4 real bugs from Phase 0 +
any newly surfaced during deep-reading), medium-priority improvements, long-term redesign
opportunities, each with estimated effort (S/M/L), risk (low/medium/high), and expected impact.
This is a recommendation document, not a decision — Phase 2 scope is still the user's call.

### 4.9 Phase 1 completion report

`docs/architecture/phase1_completion_report.md` per the contract's standing report template:
Phase Summary, Features Completed, Files Modified (should be docs/tooling only), Architecture
Changes (none — this phase is read-only w.r.t. implementation), Tests Executed, Test Results,
Coverage Changes (none expected), Performance Impact (none — baseline only), Known Issues,
Technical Debt Introduced (none expected), Recommendations (pointer to §4.8).

## 5. Testing / Regression Plan

Before starting: re-run the exact Phase 0 verification set (8 pytest tests in
`test_plugin_system.py` + `test_openclaw_http_tool_calls.py`, `llmrouter list-routers`, one
train+infer cycle on knnrouter) and record the results as the "before" baseline.

After finishing: re-run the identical set and diff against the "before" baseline. Since no
implementation code changes, the expectation is byte-identical pass/fail results. Any difference
is a stop-and-investigate condition per the contract's regression rule — not expected, but checked
for rather than assumed.

## 6. Git Workflow

Three logically separated commits, in this order:
1. Architecture documentation (`docs/architecture/*.md`, excluding phase2_recommendations.md and
   phase1_completion_report.md which depend on the rest being done)
2. Metrics tooling (`scripts/repo_metrics.py` + generated `docs/metrics/*`)
3. Phase report (`docs/architecture/phase2_recommendations.md` +
   `docs/architecture/phase1_completion_report.md`)

Each commit message follows the repo's existing style (imperative, descriptive) and is not
squashed with the others.

## 7. Completion Criteria

- No LLMRouter implementation code modified (verified via `git diff --stat` showing only
  `docs/` and `scripts/repo_metrics.py`).
- All 13 named architecture docs plus `architecture_decisions.md`, `performance_baseline.md`,
  `phase2_recommendations.md`, `phase1_completion_report.md` exist and are complete (no
  placeholders/TBDs).
- Every router in the CLI registry documented via the fixed template.
- Dependency graph, hotspot analysis, and all six sequence diagrams present.
- `docs/metrics/repository_metrics.{md,json}` generated by a working, rerunnable
  `scripts/repo_metrics.py`.
- Documentation validation checks (§4.7) pass.
- Before/after regression check shows zero differences.
- Three commits made per §6.
- This spec's approval trail plus the completion report stand as the record; **no Phase 2 work
  begins until the user explicitly approves this phase's output.**
