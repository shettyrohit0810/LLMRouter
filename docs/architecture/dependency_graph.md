# Dependency Graph

See `high_level.md` for the verification-marker legend.

## Tooling Note (Important for Reading This Doc)

The `code-review-graph` MCP tools were used per this project's `CLAUDE.md` instruction to prefer
them over manual grepping. In this session, **some worked and some didn't**:

- **Worked**: `build_or_update_graph_tool` (full build: 213 files, 1277 nodes, 12620 edges, 42
  communities, 192 execution flows detected), `get_architecture_overview_tool` (returned 42
  communities + 35 cross-community `CALLS` edges — used directly below), `list_communities_tool`.
- **Did not work**: `query_graph_tool` returned `"not_found"` for known, grep-confirmed symbols
  (e.g. `MetaRouter`, tried as a bare name, a qualified name, and a file path — all three
  `not_found`). `get_hub_nodes_tool` raised `'str' object has no attribute 'resolve'` (with an
  explicit `repo_root`) or `'NoneType' object has no attribute 'resolve'` (without one) — an
  apparent bug in that tool, not a usage error. `list_flows_tool` returned 0 flows despite the
  build reporting "flows_detected: 192" — the flow data appears to exist but isn't retrievable
  through this tool in this session.

Per this phase's design ("do not rely solely on graph analysis... validate via source"), this
document's structural graph is grep/read-verified (same methodology as
`component_diagram.md`'s), and its runtime-execution-flow section combines the 35 real `CALLS`
edges the working `get_architecture_overview_tool` call returned with the sequence diagrams
already built and source-verified in `training_pipeline.md`, `inference_pipeline.md`,
`plugin_architecture.md`, and `data_generation_pipeline.md`. Hotspot analysis (below) is therefore
grep/metrics-based, not hub/bridge-centrality-based, since those specific tools didn't return
usable results this session.

## Structural Dependency Graph

Same underlying import data as `component_diagram.md`'s diagram, redrawn here at the same altitude
for reference alongside the hotspot analysis:

```mermaid
graph LR
    CLI["llmrouter.cli"] --> Models["llmrouter.models"]
    CLI --> Utils["llmrouter.utils"]
    CLI --> CustomRouters["custom_routers"]
    Models --> Data["llmrouter.data"]
    Models --> Utils
    Data --> Utils
    Evaluation["llmrouter.evaluation"] --> Utils
    Utils --> Prompts["llmrouter.prompts"]
    OpenClaw["openclaw_router"] --> CLI
    LegacyServe["llmrouter.serve"] --> CustomRouters
    CustomTasks["custom_tasks"] --> Prompts
    CustomTasks --> Evaluation
    ComfyUINodes["ComfyUI.nodes"] --> Data
```

The `ComfyUINodes --> Data` edge is not an inference — it's directly evidenced by the graph tool's
real `CALLS` edge data (below): `ComfyUI/nodes.py::GenerateData.run` calls
`llmrouter/data/data_generation.py::generate_query_data`, `save_query_data_jsonl`, and
`llmrouter/data/generate_llm_embeddings.py::generate_llm_embeddings` — confirming
`component_diagram.md`'s flagged-as-unconfirmed guess about ComfyUI's dependencies was
directionally correct for at least the data-generation nodes, now upgraded from `[inference]` to
`[source]` for that specific edge.

## Runtime Execution Flow

Two complementary sources, both real (not inferred):

**1. Real cross-community `CALLS` edges** (from `get_architecture_overview_tool`, all 35 confirmed
`edge_kind: "CALLS"`, i.e. actual function-call relationships, not import statements):

| Caller | Callee |
|---|---|
| `ComfyUI/nodes.py::GenerateData.run` | `llmrouter/data/data_generation.py::{generate_query_data, save_query_data_jsonl}`, `generate_llm_embeddings.py::generate_llm_embeddings` |
| `custom_tasks/{complete_example,example_custom_task}.py::format_*_prompt` | `llmrouter/prompts/__init__.py::load_prompt_template` |
| `data/charades_ego/charades_ego_to_json.py::convert_charades_ego` | `llmrouter/utils/evaluation.py::{last_boxed_only_string, remove_boxed}` |
| `llmrouter/data/api_calling_evaluation.py::eval_perf` | `llmrouter/utils/evaluation.py::{last_boxed_only_string, remove_boxed, is_equiv}` |
| `llmrouter/data/api_calling_evaluation.py::main` | `llmrouter/utils/data_processing.py::process_unified_embeddings_and_routing` |
| `llmrouter/evaluation/batch_evaluator.py::_eval_{exact_match,exact_match_mc,cem,cemf1,f1,bert_score}` | `llmrouter/utils/evaluation.py::{exact_match_score, cem_score, cemf1_score, f1_score, get_bert_score}` |
| `llmrouter/models/automix/main_automix.py::convert_default_data_to_memory` | `llmrouter/utils/data_convert.py::{convert_data, convert_train_data, merge_train_test}` |
| `llmrouter/utils/prompting.py::format_{mc,gsm8k,math,commonsense_qa,mbpp,humaneval,mathvista}_prompt` | `llmrouter/prompts/__init__.py::load_prompt_template` |
| `tests/test_openclaw_http_tool_calls.py::build_test_client` | `openclaw_router/{config,server}.py::{OpenClawConfig, RouterConfig, MediaConfig, LLMConfig, create_app}` |

This table directly confirms two things stated elsewhere in this documentation set as `[source]`
claims: `evaluation_pipeline.md`'s claim that `batch_evaluator.py`'s per-metric functions delegate
to `llmrouter/utils/evaluation.py`'s actual implementations (now confirmed at the granularity of
exact function names: `_eval_f1` → `f1_score`, etc.), and it resolves
`data_generation_pipeline.md`'s previously-flagged gap about `eval_perf`'s internals — confirming
it calls `last_boxed_only_string`/`remove_boxed`/`is_equiv` from `llmrouter/utils/evaluation.py`
(math-answer-extraction helpers, consistent with `eval_perf` needing to compare free-form model
output against ground truth for tasks like MATH/GSM8K).

**2. End-to-end sequence diagrams** (source-verified in their respective docs, referenced not
duplicated here): CLI dispatch (`request_lifecycle.md`), training
(`training_pipeline.md`), inference — both route-only and full API-calling
(`inference_pipeline.md`), plugin loading (`plugin_architecture.md`), and data generation
(`data_generation_pipeline.md`). Together with the `CALLS` table above, these cover every one of
the six execution flows requested for Phase 1 (training, inference, plugin loading, CLI execution,
API calling, data generation).

## Hotspot Analysis

**Most imported modules** (grep-derived — count of distinct importing subpackages, from the
structural graph above): `llmrouter.utils` (imported by `cli`, `models`, `data`, `evaluation` — 4
importers) is the single most broadly depended-on subpackage in the repo, consistent with
`component_diagram.md`'s characterization of it as the cross-cutting-helpers layer.
`llmrouter.models.meta_router` (imported by all 20 router subclasses plus indirectly by every CLI
registry) is the most depended-on *module* specifically, though this is a single-file dependency
rather than a subpackage-level one.

**Most coupled modules** (by distinct-caller count in the real `CALLS` edge table above):
`llmrouter/utils/evaluation.py` (6 distinct callers: `eval_perf`, `charades_ego_to_json.py`, and 6
different `batch_evaluator.py` metric wrappers) and `llmrouter/prompts/__init__.py::
load_prompt_template` (9 distinct callers across `utils/prompting.py`'s task-formatting functions
plus `custom_tasks/`'s examples) are the two most-called individual functions found in the
real cross-community edge data.

**Dependency hubs, by size + coupling combined** (cross-referencing
`docs/metrics/repository_metrics.md`'s largest-modules list against the structural/call graphs
above): `llmrouter/utils/evaluation.py` (709 LOC, 6th-largest module, and the most-called-into
module in the real edge data) is the strongest refactoring-priority candidate in the repo — it is
simultaneously large and heavily depended upon, meaning a change there has the widest realistic
blast radius of any file that isn't a router's own isolated implementation.

**Refactoring candidates** (reasoning stated per candidate, not just named):

1. **`llmrouter/utils/evaluation.py`** — large + heavily coupled (above). A bug or breaking change
   here would ripple into the data-generation pipeline, the evaluation registry, and any custom
   task that reuses its helpers.
2. **`llmrouter/cli/router_chat.py`** (1066 LOC, 2nd-largest module overall per
   `docs/metrics/repository_metrics.md`) — not shown as heavily called-into in the 35-edge sample
   (chat isn't exercised by the cross-community edges captured), but its sheer size alone
   (argument parsing + Gradio UI wiring, per the README's description of the chat interface) makes
   it a candidate for splitting UI construction from argument handling, independent of coupling.
3. **The 11 trainers sharing the buggy `project_root` computation** (`configuration_system.md`) —
   not a "hotspot" in the graph-centrality sense, but a duplication hotspot: the same incorrect
   3-line snippet appears independently in 11 files, meaning the same fix has to be applied 11
   times unless consolidated into one shared helper first.

## Future Refactoring Opportunities

- Re-attempt `query_graph_tool`/`get_hub_nodes_tool`/`list_flows_tool` in a later phase (possibly
  after a `full_rebuild=True` or a `code-review-graph` version bump) — if they start working, they
  would provide betweenness-centrality-based hub/bridge data that would sharpen or contradict this
  document's grep-based hotspot analysis. This document should be revisited if that tooling starts
  working reliably.
