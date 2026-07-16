# Phase 1 — Architecture Analysis & Reverse Engineering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce complete, source-verified architecture documentation for LLMRouter (13 named
docs + 4 supporting docs + metrics tooling) with zero changes to LLMRouter implementation code,
so that Phase 2+ has a trustworthy map of the system to work from.

**Architecture:** This is a documentation-generation phase, not a feature-building one. There is no
production code to TDD against (the one exception, `scripts/repo_metrics.py`, gets its own
verification task). Each "task" below therefore follows a **Research → Draft → Validate** loop
instead of Red/Green/Refactor: gather facts (graph queries + direct source reads at exact file
paths), write the doc against a fixed required-section template, then validate against concrete,
checkable criteria (required headers present, Mermaid blocks present and syntactically valid,
internal links resolve, no fact stated without a source, no unlabeled inference). Milestones group
related tasks and each milestone ends in its own validated commit, per the user's instruction to
keep commits small and to stop-and-fix if a milestone's validation fails.

**Tech Stack:** Existing Phase 0 `.venv` (Python 3.10.20), `code-review-graph` MCP tools, Mermaid
(GitHub-native rendering, verified structurally since no local renderer is available), plain
Python `ast` module for `scripts/repo_metrics.py` (no new dependency — `ast`, `json`, `pathlib`,
`re` are all stdlib).

---

## Deliverable-to-Task Coverage Map

(Required by user instruction #2 — verified before implementation begins.)

| Spec deliverable | Task(s) |
|---|---|
| `docs/architecture/high_level.md` | Task 2.1 |
| `docs/architecture/component_diagram.md` | Task 2.2 |
| `docs/architecture/directory_structure.md` | Task 2.3 |
| `docs/architecture/class_relationships.md` | Task 2.4 |
| `docs/architecture/plugin_architecture.md` | Task 3.1 |
| `docs/architecture/router_pipeline.md` (incl. per-router template ×20) | Task 3.2, 3.3, 3.4 |
| `docs/architecture/training_pipeline.md` | Task 4.1 |
| `docs/architecture/inference_pipeline.md` | Task 4.2 |
| `docs/architecture/request_lifecycle.md` | Task 4.3 |
| `docs/architecture/data_generation_pipeline.md` | Task 5.1 |
| `docs/architecture/evaluation_pipeline.md` | Task 5.2 |
| `docs/architecture/configuration_system.md` | Task 5.3 |
| `docs/architecture/dependency_graph.md` (+ hotspot analysis) | Task 6.1, 6.2 |
| `docs/architecture/architecture_decisions.md` | Task 7.1 |
| `docs/architecture/performance_baseline.md` | Task 8.1 |
| `scripts/repo_metrics.py` + `docs/metrics/repository_metrics.{md,json}` | Task 1.1–1.3 |
| Documentation validation (Mermaid, links, script exec) | Task 9.1 |
| `docs/architecture/phase2_recommendations.md` | Task 9.2 |
| `docs/architecture/phase1_completion_report.md` | Task 9.3 |
| Before/after regression check | Task 0.1 (before), Task 9.1 (after) |
| Git workflow (small, validated, separately-committed milestones) | End of every milestone |

No spec requirement is left uncovered. Milestone 0 has no doc deliverable — it's the graph
setup + regression baseline every other milestone depends on.

---

## Milestone Order & Dependencies

```
Milestone 0 (graph setup + "before" baseline)
        │
        ├──> Milestone 1 (metrics tooling)  ──────────────┐
        │                                                  │
        ├──> Milestone 2 (core architecture docs)  <───────┤ (uses metrics numbers)
        │                                                  │
        ├──> Milestone 3 (plugin + router pipeline docs)   │
        │                                                  │
        ├──> Milestone 4 (training/inference/lifecycle)    │
        │                                                  │
        ├──> Milestone 5 (data gen / eval / config docs)   │
        │                                                  │
        ├──> Milestone 6 (dependency graph + hotspots)  <──┘ (needs metrics + graph hub queries)
        │
        ├──> Milestone 7 (architecture decisions)  <── needs M2+M3+M4+M5+M6 understanding
        │
        ├──> Milestone 8 (performance baseline)  ── independent, can run any time after M0
        │
        └──> Milestone 9 (validation pass + Phase 2 recs + completion report + final regression)
             — depends on ALL prior milestones being committed
```

Milestones 2–5 are independent of each other (each documents a different subsystem) and could be
parallelized across subagents if using subagent-driven-development; Milestone 6 needs Milestone 1's
numbers and benefits from having M2's component map done first; Milestone 7 needs the broad
understanding from M2–M6; Milestone 8 has no doc dependency, only needs the Phase 0 `.venv`;
Milestone 9 is strictly last.

**Estimated order:** 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 (sequential is simplest to validate
incrementally; 2–5 and 8 could run out of order or in parallel without breaking anything).

---

## Milestone 0: Graph Setup & Regression Baseline

**Files:** none created — this is a verification/setup milestone, no commit at the end (nothing to
commit; if the graph tool writes cache files under `.code-review-graph/`, confirm those are
already gitignored/out of scope — they live in the parent directory's `.code-review-graph/`, not
inside the LLMRouter repo, so no action needed).

- [ ] **Step 1: Build the code-review-graph for the LLMRouter checkout**

Run the MCP tool `mcp__code-review-graph__build_or_update_graph_tool` (or the correctly-named
equivalent found via `ToolSearch query:"select:mcp__code-review-graph__build_or_update_graph_tool"`
if not already loaded) targeting `/Users/shettyrohit0810/dev/LLMRouter`.

Expected: tool reports nodes/edges/files indexed > 0 for the LLMRouter tree (contrast with the
session-start reminder that showed 0/0/0 for the parent `~/dev` directory before this repo was
cloned).

- [ ] **Step 2: Capture the "before" regression baseline**

Run, in order, from `/Users/shettyrohit0810/dev/LLMRouter` with `.venv` activated:

```bash
source .venv/bin/activate
pytest tests/test_plugin_system.py tests/test_openclaw_http_tool_calls.py -v
llmrouter list-routers
llmrouter train --router knnrouter --config configs/model_config_train/knnrouter.yaml --device cpu
llmrouter infer --router knnrouter --config configs/model_config_test/knnrouter.yaml --query "baseline check" --route-only
```

Expected (matches Phase 0 exactly): 8 passed; 25 inference / 21 trainable routers listed; training
succeeds and pickles a model; inference returns a routed `model_name`. Save this output (paste
into a scratch note, not committed) — Task 9.1 diffs the "after" run against it.

**Validation:** Graph tool returns a non-empty index for LLMRouter. All four baseline commands
produce output matching the Phase 0 report's results (8/8 tests, 25/21 routers, successful train,
successful route-only infer). If anything differs from Phase 0, STOP and investigate before
proceeding — Milestone 0 exists specifically to catch drift (e.g. a stale `.venv`) before it gets
blamed on "documentation changes" later.

---

## Milestone 1: Metrics Tooling

**Files:**
- Create: `scripts/repo_metrics.py`
- Create (generated by running the script): `docs/metrics/repository_metrics.json`
- Create (generated by running the script): `docs/metrics/repository_metrics.md`

### Task 1.1: Write `scripts/repo_metrics.py`

- [ ] **Step 1: Create the script**

The script must, using only stdlib (`ast`, `json`, `pathlib`, `re`, `tomllib` — Python 3.10 doesn't
have `tomllib` built in until 3.11; use a small hand-rolled TOML dependency-array parser instead,
since adding a `toml` pip dependency for a docs tool is unnecessary and `pyproject.toml`'s
`dependencies = [...]` array is simple enough to parse with a regex against the `[project]` table):

1. Walk the repo root (`Path(__file__).resolve().parent.parent`), skipping `.venv/`, `.git/`,
   `__pycache__/`, `.code-review-graph/`, `docs/metrics/` (its own output), and any `*.egg-info/`.
2. For every `.py` file found: parse with `ast.parse`, count `ast.ClassDef` and
   `ast.FunctionDef`/`ast.AsyncFunctionDef` nodes (top-level and nested — count all, but tag
   whether each function is a method by checking if its parent in the walk is a `ClassDef`), and
   count lines via `len(text.splitlines())`.
3. Track top 10 largest modules by LOC, top 10 largest classes by LOC (end line - start line via
   `ast.get_source_segment` or `node.end_lineno - node.lineno + 1`), top 10 largest functions by
   LOC (same technique).
4. Total source files = count of all non-`.py` tracked text files too (`.yaml`, `.md`, `.json`,
   `.sh`) for the "Total source files" metric; "Python files" is the `.py`-only subset.
5. External dependencies: read `pyproject.toml`, extract the `dependencies = [...]` list under
   `[project]` via regex (`re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.DOTALL)`, then
   `re.findall(r'"([^"]+)"', match.group(1))`), plus separately list `[project.optional-dependencies]`
   entries.
6. Router count: count subdirectories of `llmrouter/models/` that are Python packages
   (contain `__init__.py` or a `router.py`) excluding `__pycache__`, plus subdirectories of
   `custom_routers/` — report both numbers and their sum, labeled separately (built-in vs. plugin
   example routers) since conflating them would misrepresent the CLI's alias-inflated count of 25.
7. CLI command count: parse `llmrouter/cli/router_main.py`, count `add_parser(` calls (each is one
   subcommand).
8. Configuration count: `len(list(Path("configs").rglob("*.yaml")))` plus
   `len(list(Path("custom_routers").rglob("config.yaml")))`, reported separately and summed.
9. Test count: two numbers, clearly labeled — (a) pytest-collectible tests: count `def test_`
   functions inside `tests/test_plugin_system.py` and `unittest.TestCase` methods matching
   `test_*` inside `tests/test_openclaw_http_tool_calls.py`; (b) standalone verification scripts:
   count of `.py` files under `tests/train_test/` and `tests/inference_test/` that are NOT
   pytest-collectible (i.e. everything else in `tests/`). This distinction matters — see Phase 0
   known issue about `tests/` not being a conventional pytest suite.
10. Emit a single Python `dict` with all the above, then:
    - Write it as `docs/metrics/repository_metrics.json` via `json.dump(..., indent=2)`.
    - Render the same dict as `docs/metrics/repository_metrics.md` — a Markdown doc with one
      section per metric category and Markdown tables for the "largest X" top-10 lists.
    - Print a one-line summary to stdout (files, LOC, classes, functions) and exit 0.

The script accepts no required CLI args (sensible defaults: repo root = its own parent directory)
so it's trivially rerunnable in later phases: `python scripts/repo_metrics.py`.

- [ ] **Step 2: Run the script and sanity-check output**

```bash
source .venv/bin/activate
python scripts/repo_metrics.py
```

Expected: exits 0, prints a non-zero file/LOC/class/function summary, and creates both
`docs/metrics/repository_metrics.json` and `docs/metrics/repository_metrics.md`. Manually inspect
the JSON for sane values (Python file count should be in the same ballpark as
`find . -name '*.py' | grep -v .venv | wc -l` run independently as a cross-check; router count
should be 18 built-in + 2 example plugins per the `llmrouter/models/` and `custom_routers/`
listing already confirmed in Phase 0/this planning pass).

- [ ] **Step 3: Lint the script**

```bash
python -m py_compile scripts/repo_metrics.py
ruff check scripts/repo_metrics.py 2>&1 || echo "ruff not installed, skipping — noted in completion report"
```

Expected: `py_compile` succeeds silently (syntax valid). `ruff` runs clean if available; if not
installed, note that in the Phase 1 completion report rather than installing a new dev dependency
mid-phase.

**Validation (Milestone 1):** `docs/metrics/repository_metrics.json` and `.md` both exist,
contain the same numbers, and the numbers cross-check against independent `find`/`wc` spot checks.
Script re-run a second time produces byte-identical JSON (proves determinism/rerunnability).

- [ ] **Step 4: Commit**

```bash
git add scripts/repo_metrics.py docs/metrics/repository_metrics.json docs/metrics/repository_metrics.md
git commit -m "$(cat <<'EOF'
Add repository metrics tooling

Rerunnable script producing file/class/function/LOC counts, largest
modules/classes/functions, external dependency list, and router/CLI/
config/test counts. Feeds the Phase 1 architecture docs and gives
future phases a baseline to diff against for drift.
EOF
)"
```

---

## Milestone 2: Core Architecture Docs

**Files:**
- Create: `docs/architecture/high_level.md`
- Create: `docs/architecture/component_diagram.md`
- Create: `docs/architecture/directory_structure.md`
- Create: `docs/architecture/class_relationships.md`

### Task 2.1: `high_level.md`

- [ ] **Step 1: Research**

Read `README.md` (already read in full during Phase 0 — reuse that understanding), `llmrouter/__init__.py`,
`pyproject.toml`, and run `mcp__code-review-graph__get_architecture_overview_tool` and
`mcp__code-review-graph__list_communities_tool` against the LLMRouter graph.

- [ ] **Step 2: Write the doc**

Required sections (exact headers): `## Purpose`, `## Why This Architecture` (explain, with
inference labeling where the reasoning isn't explicit in code/docs, why the project is organized
as a pip-installable library + CLI + plugin system rather than e.g. a monolithic script or a
web service — cite the plugin system's stated goal in the README: "add custom router
implementations without modifying the core codebase"), `## Major Subsystems` (one paragraph each
for: CLI, models/routers, data pipeline, evaluation, plugin system, serve/OpenClaw layer — each
paragraph states responsibility + why it's separated from its neighbors), `## How Subsystems
Relate` (prose + a reference to the Mermaid diagram in `component_diagram.md`, not a duplicate
diagram), `## Design Tradeoffs`, `## Limitations`, `## Future Refactoring Opportunities`.

- [ ] **Step 3: Validate**

Confirm every claim in `## Major Subsystems` cites either a file path (source-verified) or is
explicitly prefixed "Inference:" if the reasoning isn't stated anywhere in the repo. Confirm no
section is empty/placeholder.

### Task 2.2: `component_diagram.md`

- [ ] **Step 1: Research**

For each top-level `llmrouter/` subpackage (`cli`, `data`, `evaluation`, `models`, `prompts`,
`serve`, `utils`) plus `plugin_system.py`, `meta_router.py`, `base_trainer.py`: run
`mcp__code-review-graph__query_graph_tool` with `pattern="imports_of"` and `pattern="callers_of"`
against each subpackage's `__init__.py` to get real dependency edges, then open the actual files
(already enumerated during planning: e.g. `llmrouter/utils/` has 17 files — `api_calling.py`,
`conversation.py`, `evaluation.py`, `data_loader.py`, `router_helpers.py`, `constants.py`,
`prompting.py`, `data_convert.py`, `tensor_utils.py`, `setup.py`, `embeddings.py`,
`arena_conversation.py`, `data_processing.py`, `model_loader.py`, `progress.py`,
`dataframe_utils.py`) to confirm what each actually does, not just its name.

- [ ] **Step 2: Write the doc**

One `###` subsection per top-level directory (`llmrouter/cli`, `llmrouter/models`,
`llmrouter/data`, `llmrouter/evaluation`, `llmrouter/prompts`, `llmrouter/serve`,
`llmrouter/utils`, `custom_routers`, `custom_tasks`, `openclaw_router`, `ComfyUI`, `scripts`,
`configs`, `notebooks`), each with exactly these fields (per the original Phase 1 spec's
per-directory requirement): **Purpose**, **Main Classes**, **Dependencies**, **Entry Points**,
**Responsibilities**, **Future Refactoring Opportunities**. Precede the subsections with one
Mermaid `graph TD` diagram showing directory-to-directory dependency edges (derived from the
graph-tool queries in Step 1, not guessed).

- [ ] **Step 3: Validate**

Every "Main Classes" entry must be a class that actually exists at the stated file path (spot
check 3 at random by opening the file). Mermaid block must use valid `graph TD` syntax (no
dangling edges, every node referenced is defined).

### Task 2.3: `directory_structure.md`

- [ ] **Step 1: Research**

Run `find . -maxdepth 3 -type d | grep -v -E '\.venv|\.git|__pycache__|egg-info'` from the repo
root and cross-reference against the Phase 0 report's directory explanation (§3 of
`PHASE0_REPORT.md`) as a starting point — this doc supersedes it with per-directory rationale, not
just a listing.

- [ ] **Step 2: Write the doc**

An annotated tree (code block) followed by one paragraph per top-level directory explaining not
just what's in it but *why it's a separate top-level directory* (e.g. why `custom_routers/` and
`custom_tasks/` are siblings of `llmrouter/` rather than nested inside it — inferred reason: they
must be importable from the repo root / user's CWD without being part of the installed package,
supporting the plugin discovery paths documented in the README's "Plugin Discovery" section).

- [ ] **Step 3: Validate**

Every directory in the `find` output from Step 1 is either documented or explicitly noted as
out-of-scope (e.g. `.github/`, `assets/`).

### Task 2.4: `class_relationships.md`

- [ ] **Step 1: Research**

Read `llmrouter/models/meta_router.py` and `llmrouter/models/base_trainer.py` in full (these are
the two base classes everything else extends — confirmed in Phase 0 by the README's own
`MyRouter(MetaRouter)` example and the `gmtrouter` bug being exactly a violation of the
`MetaRouter.__init__(model=..., yaml_path=...)` contract). For each of the 18 built-in router
subpackages, open `router.py` (and `trainer.py` where present) far enough to confirm the class
signature: `class XRouter(MetaRouter)` / `class XTrainer(BaseTrainer)`.

- [ ] **Step 2: Write the doc**

A Mermaid `classDiagram` showing `MetaRouter` and `BaseTrainer` at the root with every concrete
router/trainer class as a child (derived, not guessed, from Step 1's confirmed signatures), plus
prose explaining the shared contract each subclass must fulfill (`route_single`, `route_batch` for
routers; `train` for trainers — confirmed by reading `meta_router.py`/`base_trainer.py`'s abstract
methods) and what happens when a subclass violates it (cite the `gmtrouter` bug from Phase 0 as a
concrete real-world example of contract violation).

- [ ] **Step 3: Validate**

Every class in the Mermaid diagram corresponds to a `grep`-confirmed `class X(MetaRouter)` or
`class X(BaseTrainer)` line in the actual source.

**Validation (Milestone 2):** All four files exist with all required sections populated (no
placeholder text), Mermaid diagrams present in `component_diagram.md` and `class_relationships.md`
are structurally valid (every edge references a defined node), and at least 3 spot-checked class/
file claims per doc are confirmed against actual source.

- [ ] **Step 4: Commit**

```bash
git add docs/architecture/high_level.md docs/architecture/component_diagram.md docs/architecture/directory_structure.md docs/architecture/class_relationships.md
git commit -m "Add core architecture docs (high-level, components, directory structure, class relationships)"
```

---

## Milestone 3: Plugin System & Router Pipeline Docs

**Files:**
- Create: `docs/architecture/plugin_architecture.md`
- Create: `docs/architecture/router_pipeline.md`

### Task 3.1: `plugin_architecture.md`

- [ ] **Step 1: Research**

Read `llmrouter/plugin_system.py` in full. Read the "Plugin Discovery" section of `README.md`
(already read in Phase 0: discovers from `./custom_routers/`, `~/.llmrouter/plugins/`, and
`$LLMROUTER_PLUGINS`). Read `custom_routers/randomrouter/` and `custom_routers/thresholdrouter/`
as the two working examples. Cross-reference against the Phase 0 finding that
`tests/test_plugin_system.py` already exercises this discovery mechanism successfully (3/3 pass).

- [ ] **Step 2: Write the doc**

Sections: `## Why a Plugin System` (cite the README's stated goal directly — this one has an
explicit stated rationale, not an inference), `## Discovery Mechanism` (exact algorithm: which
directories are scanned, in what order, how name collisions are resolved), `## Registration`
(how a discovered router/trainer pair gets into the registry the CLI reads from — trace this by
reading `plugin_system.py`'s registry class), a Mermaid `sequenceDiagram` for **plugin loading**:
CLI startup → `discover_and_register_plugins` → per-plugin-dir scan → per-file import attempt →
registry population, `## The `try/except` Import-Guard Pattern` (document the pattern seen in
`llmrouter/models/__init__.py` during Phase 0 — e.g. `GraphRouter`/`CausalLMRouter` wrapped in
`try/except Exception: X = None` — explain what problem this solves (one router's missing optional
dependency shouldn't crash the whole package import) and what it costs (silent `None` values that
only surface as a confusing error much later, at instantiation time, rather than at import time)),
`## Known Gap` (the Phase 0 finding: `KNNMultiRoundRouter`/`LLMMultiRoundRouter` aren't exported
from `llmrouter/models/__init__.py` at all — not even guarded — yet the CLI still works because
`llmrouter/cli/router_inference.py` imports them directly from their submodules, bypassing the
package's `__all__`. Document this as a real architectural inconsistency: two different, undocumented
router-loading paths exist (via `llmrouter.models` package vs. via direct submodule import in the
CLI), `## Design Tradeoffs`, `## Limitations`, `## Future Refactoring Opportunities` (e.g.
unifying the two loading paths).

- [ ] **Step 3: Validate**

The claimed discovery directory list and the `try/except` pattern claim are both re-confirmed by
re-reading the exact line ranges cited, not from memory of Phase 0.

### Task 3.2: `router_pipeline.md` — general lifecycle section

- [ ] **Step 1: Research**

Read `llmrouter/cli/router_main.py`, `llmrouter/cli/router_train.py`,
`llmrouter/cli/router_inference.py` end to end to trace: argparse subcommand → registry lookup →
router class instantiation (`XRouter(yaml_path)`) → for train, `XTrainer(router=..., device=...)`
+ `.train()`; for infer, `.route_single()`/`.route_batch()` then (non-route-only) the API-calling
step. Cross-reference against the two working example runs from Phase 0
(`llmrouter train --router knnrouter ...`, `llmrouter infer --router knnrouter ... --route-only`).

- [ ] **Step 2: Write the doc — Part A (lifecycle)**

Sections: `## Router Lifecycle Overview`, a Mermaid `sequenceDiagram` for **CLI execution**
(user → `llmrouter` entrypoint → argparse → registry lookup → router construction →
train-or-infer → output), `## Registry: Built-in vs. Plugin Routers` (how `ROUTER_REGISTRY` in
`llmrouter/cli/router_inference.py` merges package-exported routers with plugin-discovered ones —
cross-reference `plugin_architecture.md` rather than re-explaining discovery), `## Config-Path
Resolution` (the Phase 0-documented behavior that relative paths in YAML configs resolve against
the installed package location, not CWD — cross-reference `configuration_system.md` for the full
treatment, just summarize here with a pointer).

**Validation:** Sequence diagram's message order matches the actual call order confirmed by
reading the three CLI files in Step 1 — not assumed from the README's usage examples alone.

### Task 3.3: `router_pipeline.md` — per-router documentation (Part 1 of 2: statistical/lightweight routers)

- [ ] **Step 1: Research & document, one router at a time**

For each of these 8 routers — `knnrouter`, `svmrouter`, `mfrouter`, `mlprouter`, `elorouter`,
`smallest_llm`, `largest_llm`, `randomrouter` (custom plugin) — read `router.py` (+ `trainer.py`
where present) at `llmrouter/models/<name>/` (or `custom_routers/randomrouter/` for the plugin
example) and the paired YAML configs at `configs/model_config_{train,test}/<name>.yaml`. All 8
were confirmed working end-to-end in Phase 0 (trained and/or route-only-inferred successfully),
so "Advantages/Limitations" can cite that concrete verification rather than speculating.

- [ ] **Step 2: Write one template block per router**

Append to `router_pipeline.md` under `## Per-Router Documentation`, one `###` subsection per
router using this **exact fixed template** (per user instruction #4):

```markdown
### <router_name>

- **Purpose:**
- **Algorithm:**
- **Training Flow:**
- **Inference Flow:**
- **Inputs:**
- **Outputs:**
- **Configuration:** (link to the actual YAML path(s))
- **Dependencies:**
- **Complexity:** (Big-O where meaningful, e.g. KNN's O(n) lookup, or "N/A — rule-based" where
  there's no meaningful complexity claim to make)
- **Advantages:**
- **Limitations:** (cite the Phase 0 verification result — e.g. "Verified working in Phase 0:
  trains cleanly on CPU with the example dataset in ~9s")
- **Potential Improvements:**
```

- [ ] **Step 3: Validate**

Every "Configuration" field links to a YAML file that actually exists at the stated path (all 8
already confirmed to exist during Phase 0). Every "Training Flow"/"Inference Flow" claim traces to
a specific method in the router's/trainer's source, not the README's marketing description alone.

### Task 3.4: `router_pipeline.md` — per-router documentation (Part 2 of 2: neural/complex/blocked routers)

- [ ] **Step 1: Research & document the remaining 12 routers**

`graphrouter`, `routerdc` (aliased `dcrouter`), `hybrid_llm`, `automix`, `causallm_router`,
`gmtrouter`, `personalizedrouter`, `router_r1`, `tsrouter`, `knnmultiroundrouter`,
`llmmultiroundrouter`, `thresholdrouter` (custom plugin). Read each `router.py`/`trainer.py`. For
the 5 that failed in Phase 0 (`dcrouter`, `hybrid_llm`, `gmtrouter`, `tsrouter`, `automix`,
`causallm_router` — 6, not 5), read far enough into the actual failure point to confirm the Phase 0
finding is fully understood (e.g. for `gmtrouter`, confirm by reading `gmtrouter/router.py`'s
`__init__` that it genuinely omits `model=` from its `super().__init__()` call — this was already
diagnosed in Phase 0 from the traceback, but Phase 1 requires source-level confirmation, not just
a traceback interpretation). For `knnmultiroundrouter`/`llmmultiroundrouter`, additionally confirm
the CLI-vs-package import discrepancy from `plugin_architecture.md`'s "Known Gap" section applies
here specifically.

- [ ] **Step 2: Write one template block per router**

Same exact template as Task 3.3, appended to the same `## Per-Router Documentation` section. For
the 6 broken routers, "Limitations" states the exact Phase 0 error (file:line where confirmed) and
"Potential Improvements" proposes the concrete fix (e.g. for `gmtrouter`: "pass `model=` through
to `MetaRouter.__init__`, per the pattern every other router follows"). For `router_r1` (GPU-only,
not attempted in Phase 0 or here — no CPU-only environment available), state that plainly rather
than guessing at its behavior.

- [ ] **Step 3: Validate**

All 6 "broken router" limitation claims are re-confirmed against actual source (not just the
Phase 0 traceback) — this is where user instruction #5 ("every architecture statement backed by
source inspection, runtime verification, or explicit inference label") matters most, since it
would be easy to just copy the Phase 0 traceback without re-deriving the root cause from source.

**Validation (Milestone 3):** `plugin_architecture.md` complete with sequence diagram.
`router_pipeline.md` contains the lifecycle section, CLI sequence diagram, and exactly 20 per-router
template blocks (18 built-in + 2 plugin examples) — `router_r1` included as documented-but-untested,
noted as such. No template block has an empty field.

- [ ] **Step 4: Commit**

```bash
git add docs/architecture/plugin_architecture.md docs/architecture/router_pipeline.md
git commit -m "Add plugin architecture and full per-router pipeline documentation"
```

---

## Milestone 4: Training / Inference / Request Lifecycle Docs

**Files:**
- Create: `docs/architecture/training_pipeline.md`
- Create: `docs/architecture/inference_pipeline.md`
- Create: `docs/architecture/request_lifecycle.md`

### Task 4.1: `training_pipeline.md`

- [ ] **Step 1: Research**

Read `llmrouter/models/base_trainer.py` and at least 3 concrete `trainer.py` implementations
spanning different training styles (`knnrouter/trainer.py` — sklearn-fit, no epochs;
`mlprouter/trainer.py` — PyTorch epoch loop, confirmed in Phase 0 to run 100 epochs;
`graphrouter/trainer.py` — GNN epoch loop, confirmed in Phase 0 to run 100 epochs on CPU). Confirm
where "Created directory: .../llmrouter/saved_models/<router>/" comes from (the package-relative
path resolution already documented as Known Issue #7 in `PHASE0_REPORT.md` — trace it to source
here rather than re-stating the Phase 0 finding as-is).

- [ ] **Step 2: Write the doc**

Sections: `## Why Training Is Router-Specific` (inference, since not stated explicitly: each
router's underlying model is different enough — KNN vs. sklearn SVM vs. PyTorch MLP vs. PyTorch
Geometric GNN — that a single generic `Trainer.train()` couldn't meaningfully unify them beyond the
shared `BaseTrainer` contract), `## Shared Contract` (what `BaseTrainer` actually requires
subclasses to implement, confirmed from source), a Mermaid `sequenceDiagram` for **training**:
CLI → registry → router construction (loads YAML + data per `MetaRouter.__init__`) → trainer
construction → `.train()` → model save, `## Model Persistence` (the package-relative path
behavior, source-cited), `## Design Tradeoffs`, `## Limitations`, `## Future Refactoring
Opportunities`.

- [ ] **Step 3: Validate**

Sequence diagram matches the actual observed Phase 0 CLI output for `llmrouter train --router
knnrouter ...` (the printed "Loading router and trainer..." / "Training completed" lines trace to
specific print statements in the CLI source — confirm this, don't assume).

### Task 4.2: `inference_pipeline.md`

- [ ] **Step 1: Research**

Read `llmrouter/cli/router_inference.py` in full, and `llmrouter/utils/api_calling.py` (the module
that raised the Phase 0-observed `ValueError: API_KEYS environment variable is not set`). Confirm
the exact code path: `route_single`/`route_batch` → (if not `--route-only`) `call_api(...)` →
`_parse_api_keys(...)` → the observed error.

- [ ] **Step 2: Write the doc**

Sections: `## Two Inference Modes` (route-only vs. full — both confirmed working/failing-cleanly
in Phase 0), two Mermaid `sequenceDiagram`s: one for **route-only inference** (query → embedding →
router decision → JSON output, no network call) and one for **the API-calling step**
(router decision → `call_api` → key resolution → provider HTTP call → response), `## API Key
Resolution` (the dict/array/single-string formats from the README, confirmed against
`_parse_api_keys` source), `## Design Tradeoffs`, `## Limitations` (e.g. the clean-failure behavior
observed in Phase 0 is a tradeoff worth naming: fails late, after the (potentially expensive)
embedding/routing step, rather than validating `API_KEYS` up front), `## Future Refactoring
Opportunities`.

- [ ] **Step 3: Validate**

The `_parse_api_keys` error message quoted in the doc matches the actual source string exactly
(not paraphrased), and matches what Phase 0 observed at runtime.

### Task 4.3: `request_lifecycle.md`

- [ ] **Step 1: Research**

This doc ties together Milestones 2–4's individual sequence diagrams rather than introducing new
research — re-read `llmrouter/cli/router_main.py`'s argparse setup to confirm the exact subcommand
→ function dispatch table.

- [ ] **Step 2: Write the doc**

One comprehensive Mermaid `sequenceDiagram` covering the full `llmrouter <cmd> ...` invocation from
shell to output, referencing (via prose, not diagram duplication) the more detailed per-pipeline
diagrams in `training_pipeline.md`/`inference_pipeline.md`/`plugin_architecture.md` for the parts
that branch out. Include a short `## Error Handling` section confirming, from source, how
uncaught exceptions in a router/trainer surface to the CLI user (e.g. the JSON `{"success": false,
"error": ..., "traceback": ...}` shape observed for the missing-API-key case in Phase 0 — confirm
this shape is produced by a `try/except` in `router_inference.py`, not by argparse or some outer
handler).

- [ ] **Step 3: Validate**

Diagram's top-level dispatch matches `router_main.py`'s actual `add_parser`/`set_defaults` wiring,
confirmed by re-reading it (not inferred from the `--help` output alone).

**Validation (Milestone 4):** All three docs exist, each with at least one Mermaid
`sequenceDiagram`, and every quoted error message / print statement is verified against actual
source text (exact match, not paraphrase).

- [ ] **Step 4: Commit**

```bash
git add docs/architecture/training_pipeline.md docs/architecture/inference_pipeline.md docs/architecture/request_lifecycle.md
git commit -m "Add training, inference, and request lifecycle pipeline docs"
```

---

## Milestone 5: Data Generation, Evaluation, Configuration Docs

**Files:**
- Create: `docs/architecture/data_generation_pipeline.md`
- Create: `docs/architecture/evaluation_pipeline.md`
- Create: `docs/architecture/configuration_system.md`

### Task 5.1: `data_generation_pipeline.md`

- [ ] **Step 1: Research**

Read `llmrouter/data/data_generation.py`, `llmrouter/data/generate_llm_embeddings.py`,
`llmrouter/data/api_calling_evaluation.py`, and `llmrouter/data/sample_config.yaml`'s referenced
structure (the README's 3-step pipeline: query data → LLM embeddings → API calling/evaluation).
Cross-reference against `data/example_data/` (already inspected in Phase 0: `llm_candidates/`,
`query_data/`, `routing_data/`) to confirm what the pipeline's output actually looks like on disk.

- [ ] **Step 2: Write the doc**

Sections: `## Why a 3-Step Pipeline` (separating query extraction, embedding generation, and
API-calling/evaluation into distinct scripts — inferred rationale: step 3 is the only one requiring
paid API calls and is the most expensive/failure-prone, so keeping it separable from the cheap,
deterministic steps 1–2 lets users re-run just step 3 after a partial failure, without
re-generating embeddings), a Mermaid `sequenceDiagram` for **data generation** (config →
step 1 query JSONL → step 2 LLM embeddings JSON → step 3 per-query API calls + evaluation →
unified routing data JSONL), `## Output File Formats` (cite the README's documented schema,
cross-checked against the actual `data/example_data/` files' structure), `## Design Tradeoffs`,
`## Limitations`, `## Future Refactoring Opportunities`.

- [ ] **Step 3: Validate**

Every output filename claimed (`query_data_train.jsonl`, `default_llm_embeddings.json`, etc.)
matches an actual file observed in `data/example_data/` during Phase 0/this research pass.

### Task 5.2: `evaluation_pipeline.md`

- [ ] **Step 1: Research**

Read `llmrouter/evaluation/__init__.py`, `llmrouter/evaluation/batch_evaluator.py`,
`llmrouter/evaluation/example.py`, and `llmrouter/utils/evaluation.py`. Confirm the
`@evaluation_metric(...)` registration decorator pattern referenced in the README's custom-task
example (`custom_tasks/my_tasks.py`'s `@evaluation_metric('my_metric')`).

- [ ] **Step 2: Write the doc**

Sections: `## Metric Registration` (decorator-based registry pattern, source-confirmed), `## Task
→ Metric Resolution` (how a task name resolves to its default metric, per the README's
`@register_prompt('my_task', default_metric='my_metric')` pattern — confirm in
`llmrouter/utils/prompting.py`), `## Batch Evaluation`, `## Design Tradeoffs`, `## Limitations`,
`## Future Refactoring Opportunities`.

- [ ] **Step 3: Validate**

The decorator names and signatures quoted match actual source, not the README's simplified example
alone (the README example is illustrative; the doc must confirm against the real implementation).

### Task 5.3: `configuration_system.md`

- [ ] **Step 1: Research**

Re-open 3 config pairs already used in Phase 0
(`configs/model_config_{train,test}/knnrouter.yaml`, `.../mlprouter.yaml`,
`.../graphrouter.yaml`) plus `custom_routers/randomrouter/config.yaml` to confirm the common YAML
schema (`data_path`, `model_path`, `metric`, `hparam`, optional `api_endpoint`). Read
`llmrouter/models/meta_router.py`'s YAML-loading code to confirm exactly how `save_model_path`/
`load_model_path`/data paths get resolved to absolute paths — this is where the Phase 0 Known
Issue #7 (package-relative path resolution) must be traced to an exact line of code, not
re-asserted from the Phase 0 report.

- [ ] **Step 2: Write the doc**

Sections: `## Common YAML Schema` (with a representative example, and a note on which fields are
required vs. router-specific `hparam` extras), `## Path Resolution` (the exact mechanism, e.g.
"resolved relative to `os.path.dirname(<meta_router.py's own __file__>)`" or whatever the actual
source shows — state the precise mechanism, since "relative to the installed package" was Phase
0's black-box observation, not yet a source-level explanation), `## Train/Test Config Pairing`
(the convention of separate `model_config_train/` and `model_config_test/` YAMLs per router,
inferred rationale: keeps trainer-only fields like `save_model_path` out of the inference-time
config), `## Design Tradeoffs` (name the path-resolution behavior as a tradeoff explicitly:
convenient for the package's own examples, surprising for anyone expecting repo-root-relative
paths — this is Known Issue #7 from Phase 0, now fully explained rather than just observed),
`## Limitations`, `## Future Refactoring Opportunities`.

- [ ] **Step 3: Validate**

The path-resolution mechanism described is the exact mechanism found in
`meta_router.py`'s source (line-cited), not a restatement of the Phase 0 black-box behavioral
observation.

**Validation (Milestone 5):** All three docs exist. `configuration_system.md` in particular must
show the *exact* source line(s) responsible for path resolution — this is the one place Phase 0
left an open question ("known issue" observed but not explained) that Phase 1 is specifically
positioned to close.

- [ ] **Step 4: Commit**

```bash
git add docs/architecture/data_generation_pipeline.md docs/architecture/evaluation_pipeline.md docs/architecture/configuration_system.md
git commit -m "Add data generation, evaluation, and configuration system docs"
```

---

## Milestone 6: Dependency Graph & Hotspot Analysis

**Files:**
- Create: `docs/architecture/dependency_graph.md`

### Task 6.1: Generate the dependency graph

- [ ] **Step 1: Research**

Run `mcp__code-review-graph__get_hub_nodes_tool`, `mcp__code-review-graph__get_bridge_nodes_tool`,
and `mcp__code-review-graph__list_communities_tool` against the LLMRouter graph built in
Milestone 0. Cross-reference hub/bridge node results against `docs/metrics/repository_metrics.md`'s
"largest modules" list from Milestone 1 — a module can be large without being a hub, or a hub
without being large (e.g. a small `__init__.py` re-exporting many names), and the doc should
distinguish these.

- [ ] **Step 2: Write the doc — dependency graph section**

A Mermaid `graph LR` showing module-to-module dependency edges at the `llmrouter.<subpackage>`
granularity (not per-file — 100+ files would be unreadable), derived from the graph tool's actual
edge data, with `## How to Read This Graph` explaining the abstraction level chosen and why
(per-file would be complete but illegible; per-subpackage is the coarsest level that still shows
meaningful structure).

### Task 6.2: Hotspot analysis

- [ ] **Step 1: Write the doc — hotspot section**

`## Most Coupled Modules` (from bridge-node results — modules that sit between otherwise-separate
communities), `## Most Imported Modules` (from hub-node results, e.g. likely candidates:
`meta_router.py`, `plugin_system.py`, `utils/api_calling.py` — confirm rather than assume),
`## Dependency Hubs`, `## Refactoring Candidates` (cross-reference Milestone 1's "largest modules"
metric — a module that is both large AND a hub is a stronger refactoring candidate than one that's
merely large; state the reasoning, don't just list names).

- [ ] **Step 2: Validate**

Every module named in the hotspot analysis is cross-checked against both the graph tool's raw
output and the metrics script's LOC numbers — no claim rests on only one source.

**Validation (Milestone 6):** `dependency_graph.md` exists with a valid Mermaid `graph LR` block
and a hotspot analysis section whose claims are each traceable to specific graph-tool output,
quoted or referenced by name.

- [ ] **Step 3: Commit**

```bash
git add docs/architecture/dependency_graph.md
git commit -m "Add module dependency graph and hotspot analysis"
```

---

## Milestone 7: Architecture Decisions

**Files:**
- Create: `docs/architecture/architecture_decisions.md`

### Task 7.1: Write architecture decisions doc

- [ ] **Step 1: Synthesize**

This task doesn't introduce new research — it synthesizes findings already source-verified in
Milestones 2–6. Draft one entry per decision, minimum covering: (1) plugin-based router
extensibility (M3), (2) registry-based CLI dispatch with two divergent loading paths (M3's "Known
Gap"), (3) YAML-driven configuration with package-relative path resolution (M5), (4)
train/test config-pair convention (M5), (5) `try/except`-guarded optional imports for
heavy/optional routers (M3), (6) non-pytest standalone test scripts (Phase 0 finding, now
contextualized: likely these predate a formal test-suite decision and were written as manual
verification scripts during router development).

- [ ] **Step 2: Write the doc**

One `###` subsection per decision using the format: **Decision**, **Context/Tradeoff**,
**Constraints It Creates**, **Recommendation for Future Phases** (keep / revisit / fix), with
every entry cross-linking (relative Markdown link) to the milestone doc where it was originally
source-verified, rather than re-arguing the case from scratch.

- [ ] **Step 3: Validate**

Every decision entry links to a real anchor in an already-committed doc (M2–M6 must be committed
before this validates cleanly — confirms the milestone ordering in this plan is load-bearing, not
arbitrary).

**Validation (Milestone 7):** Doc exists, every decision traces to a cited prior milestone doc, no
new unverified claims introduced.

- [ ] **Step 4: Commit**

```bash
git add docs/architecture/architecture_decisions.md
git commit -m "Add architecture decisions doc synthesizing Milestones 2-6 findings"
```

---

## Milestone 8: Performance Baseline

**Files:**
- Create: `docs/architecture/performance_baseline.md`

### Task 8.1: Measure and document baseline timings

- [ ] **Step 1: Measure**

From `/Users/shettyrohit0810/dev/LLMRouter` with `.venv` activated, run each of the following 3
times and record the median wall-clock time (`time <cmd>`, reading the `real` value):

```bash
time llmrouter --help
time llmrouter list-routers
time llmrouter train --router knnrouter --config configs/model_config_train/knnrouter.yaml --device cpu
time llmrouter train --router graphrouter --config configs/model_config_train/graphrouter.yaml
time llmrouter infer --router knnrouter --config configs/model_config_test/knnrouter.yaml --query "perf baseline" --route-only
```

(The `graphrouter` training run is included per the design's §4.6 as a contrasting neural-router
data point alongside the fast knnrouter baseline.)

- [ ] **Step 2: Write the doc**

Sections: `## Measurement Conditions` (exact machine spec: Python 3.10.20, macOS arm64, CPU-only,
this specific `.venv`, date measured — explicitly scoped as a single-machine baseline, not a
general performance claim), a Markdown table of the 5 measurements (median of 3 runs each),
`## What This Baseline Is For` (future-phase optimization comparison point, per the user's stated
purpose), `## Known Confounds` (e.g. first-run model downloads from HuggingFace Hub for
`knnrouter`'s Longformer embedding model add one-time latency not representative of steady-state
runs — note this since Phase 0/this research already observed the "Loading weights" HF download
step during inference).

- [ ] **Step 3: Validate**

All 5 timings are real measured values from this session, not estimated — re-confirm by checking
each command's captured output includes a `real` time line.

**Validation (Milestone 8):** Doc exists with 5 real (not estimated) timings, explicit
measurement-condition caveats, and a stated purpose tying it to future optimization phases.

- [ ] **Step 4: Commit**

```bash
git add docs/architecture/performance_baseline.md
git commit -m "Add CPU baseline performance measurements for startup, plugin loading, training, and inference"
```

---

## Milestone 9: Validation Pass, Phase 2 Recommendations, Completion Report

**Files:**
- Create: `docs/architecture/phase2_recommendations.md`
- Create: `docs/architecture/phase1_completion_report.md`

### Task 9.1: Documentation validation pass

- [ ] **Step 1: Mermaid syntax check**

For every `.md` file under `docs/architecture/`, extract each ```` ```mermaid ```` block and
manually verify: every node referenced in an edge is defined, diagram type declaration
(`graph`/`sequenceDiagram`/`classDiagram`) is valid, no unescaped special characters break label
parsing. List the count of diagrams checked and confirm all pass.

- [ ] **Step 2: Link check**

For every relative Markdown link (`[text](./other.md)` or `[text](other.md#anchor)`) across all
new docs, confirm the target file exists and, for anchors, that a matching header exists in the
target. A simple `grep -roE '\]\([^)]+\)' docs/architecture/` pass followed by manual resolution of
each hit is sufficient — no new tooling needed for this one-time check.

- [ ] **Step 3: Re-run `scripts/repo_metrics.py`**

```bash
python scripts/repo_metrics.py
```

Expected: exits 0 (already validated in Milestone 1; re-confirm here as part of the final
validation sweep since other milestones may have added new `.md`/`.py` files that shift the
"Total source files" count — that's expected and fine, just confirm no crash).

- [ ] **Step 4: Final regression re-check**

Re-run the exact Milestone 0 baseline commands:

```bash
source .venv/bin/activate
pytest tests/test_plugin_system.py tests/test_openclaw_http_tool_calls.py -v
llmrouter list-routers
llmrouter train --router knnrouter --config configs/model_config_train/knnrouter.yaml --device cpu
llmrouter infer --router knnrouter --config configs/model_config_test/knnrouter.yaml --query "final regression check" --route-only
```

Diff the results against the Milestone 0 "before" baseline. Expected: identical pass/fail counts
and router counts (byte-identical where output is deterministic; the trained-model artifact and
routed model name may legitimately differ run-to-run only if the underlying algorithm has
randomness — knnrouter/route-only inference should be deterministic given the same query, so the
routed `model_name` should match exactly).

- [ ] **Step 5: Confirm zero implementation-code diff**

```bash
git diff 8efc75e --stat -- llmrouter/ custom_routers/ custom_tasks/ configs/ tests/ openclaw_router/ ComfyUI/ notebooks/ data/
```

Expected: empty output (no changes to any implementation/config/test path since the Phase 0 base
commit `8efc75e`). This is the concrete, checkable proof behind user instruction #4.

**Validation:** All 4 sub-checks (Mermaid, links, metrics script, regression) pass with zero
findings requiring a fix. If any Mermaid diagram or link is broken, fix it now (this is the one
point in the plan where going back to edit an earlier milestone's file is expected and correct)
and re-run this task's checks before proceeding.

### Task 9.2: `phase2_recommendations.md`

- [ ] **Step 1: Compile findings**

Pull together: the 4 confirmed-broken routers from Phase 0 (`dcrouter`, `hybrid_llm`, `gmtrouter`)
plus whichever of `tsrouter`/`automix`/`causallm_router` turned out, after Phase 1's deeper source
reading in Milestone 3, to be genuine bugs vs. genuinely external/environmental blockers (the
per-router docs from Milestone 3 are the source of truth here — this task doesn't re-diagnose, it
categorizes what's already documented). Plus the plugin-loading inconsistency from Milestone 3,
the two-divergent-import-paths gap, and the `tests/` pytest-layout collision from Phase 0.

- [ ] **Step 2: Write the doc**

Three sections — `## Immediate Fixes` (small, low-risk, e.g. the `gmtrouter` missing `model=` arg,
the `hybrid_llm` config/data mismatch), `## Medium-Priority Improvements` (e.g. unifying the
router-loading paths, fixing the `dcrouter` CPU dtype bug, adding `__init__.py` to
`tests/train_test/`/`tests/inference_test/` to fix pytest collection), `## Long-Term Redesign
Opportunities` (e.g. converting the standalone `tests/train_test/`/`tests/inference_test/` scripts
into a real pytest suite with fixtures, given they already have working underlying logic — this
directly serves the standing contract's "Testing is mandatory" rule for future phases). Each item:
**Estimated Effort** (S/M/L), **Risk** (low/medium/high), **Expected Impact**.

- [ ] **Step 3: Validate**

Every recommendation traces to a specific finding already documented in a Milestone 2–8 doc
(no new claims invented at report-writing time).

### Task 9.3: `phase1_completion_report.md`

- [ ] **Step 1: Write the report**

Following the contract's standing template: **Phase Summary**, **Features Completed** (list of
the 17 docs + metrics tooling), **Files Modified** (must show only `docs/` + `scripts/` — paste
the Task 9.1 Step 5 `git diff --stat` output showing zero implementation changes as proof),
**Architecture Changes** ("None — Phase 1 is read-only with respect to implementation"), **Tests
Executed** (list the exact commands from Task 9.1 Step 4), **Test Results** (8/8 pass, router
counts, train/infer success — quote the actual output), **Coverage Changes** ("None — no test code
added or modified"), **Performance Impact** ("None — Milestone 8 recorded a baseline only, no
implementation changed"), **Known Issues** (pointer to `phase2_recommendations.md`), **Technical
Debt Introduced** ("None — the only new code is `scripts/repo_metrics.py`, a standalone tool with
no runtime coupling to LLMRouter's own code paths"), **Recommendations** (pointer to
`phase2_recommendations.md`).

**Validation (Milestone 9):** Both new docs exist, Task 9.1's 4 validation sub-checks all passed
(re-confirm in this doc), and the completion report's "Files Modified" claim is backed by the
literal `git diff --stat` output rather than a summary.

- [ ] **Step 2: Commit**

```bash
git add docs/architecture/phase2_recommendations.md docs/architecture/phase1_completion_report.md
git commit -m "$(cat <<'EOF'
Add Phase 2 recommendations and Phase 1 completion report

Closes out Phase 1: all architecture docs validated (Mermaid syntax,
internal links, metrics script rerun, full regression re-check
against the Milestone 0 baseline with zero differences). Zero
implementation code changed — confirmed via git diff --stat against
the Phase 0 base commit.
EOF
)"
```

- [ ] **Step 3: Stop**

Per the contract and the design spec: **do not begin Phase 2.** Report completion to the user and
wait for explicit approval.

---

## Plan Self-Review

**Spec coverage:** Checked against both the original Phase 1 task list and the 12 user
refinements — see the Deliverable-to-Task Coverage Map above; every named file has at least one
task, every refinement (graph-tool-plus-source-validation methodology; why/tradeoffs/limitations
depth; metrics script with the exact two output files and exact field list; fixed 12-field router
template; `architecture_decisions.md`; hotspot analysis; performance baseline; documentation
validation; `phase2_recommendations.md`; 3+ logically-separated commits — expanded here to 9 small
milestone commits, which is a strict refinement of "at least 3," not a deviation; zero
implementation-code-change constraint; final regression re-check) is addressed by name in at least
one task's steps.

**Placeholder scan:** No task step says "add appropriate docs" or "write tests for the above"
without specifying exact required section headers, exact files to inspect, or exact validation
commands. The one place this plan necessarily can't pre-write final content is doc *prose* itself
(impossible to know before the research step what the source actually says) — every such task
instead pins down the required section headers, the exact source files to read, and the exact
validation check, which is the correct level of specificity for a documentation-generation plan
(the analogous "no placeholders" failure here would be a task that just said "document the plugin
system," which none of them do).

**Type/name consistency:** Router names used consistently across Tasks 3.3/3.4 match the actual
`llmrouter/models/` subpackage names confirmed during planning (18 built-in + `randomrouter` +
`thresholdrouter` = 20). File paths for `llmrouter/utils/*`, `llmrouter/data/*`,
`llmrouter/evaluation/*`, `llmrouter/serve/*` used in Milestones 2/4/5 match the actual `find`
output gathered during planning, not guessed names.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-07-15-phase1-architecture-analysis.md`.
Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks,
fast iteration. Well-suited here since Milestones 2–5 document independent subsystems and several
tasks within them (e.g. Tasks 3.3/3.4's 20 router write-ups) are naturally parallelizable, and each
subagent gets a self-contained brief (exact files to read, exact template, exact validation).

**2. Inline Execution** — Execute tasks in this session using executing-plans, batch execution with
checkpoints for your review.

Which approach?
