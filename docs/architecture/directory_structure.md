# Directory Structure

See `high_level.md` for the verification-marker legend. This doc supersedes the directory listing
in the repo-root `PHASE0_REPORT.md` §3 — that one was a first-pass listing; this one explains *why*
each top-level directory is a separate directory, not just what's in it.

## Annotated Tree

```
LLMRouter/
├── llmrouter/              # the installable package (pip install -e .)
│   ├── cli/                # argparse dispatch: train/infer/chat/list-routers/version/serve
│   ├── models/              # 18 router subpackages + MetaRouter/BaseTrainer base classes
│   ├── data/                 # offline data-gen pipeline + runtime DataLoader
│   ├── evaluation/            # metric registry + batch evaluation
│   ├── prompts/                # prompt template resources
│   ├── serve/                   # OpenAI-compatible server — NOT the one the CLI uses (see high_level.md)
│   ├── utils/                    # cross-cutting helpers (17 files, flat)
│   ├── saved_models/               # NOT checked in — created at train time (gitignored, see below)
│   └── plugin_system.py             # generic dynamic-import plugin loader (dependency-free)
├── custom_routers/          # plugin examples (randomrouter, thresholdrouter) — sibling of llmrouter/,
│                              not nested inside it, so it stays importable as `custom_routers.X`
│                              from the repo root/CWD without being part of the installed package
├── custom_tasks/            # plugin examples for tasks/metrics, same sibling rationale
├── configs/
│   ├── model_config_train/  # one YAML per built-in router, paired with model_config_test/
│   └── model_config_test/    # matching inference-time configs (see configuration_system.md)
├── data/                     # the ONLY dataset partially checked into the repo is example_data/;
│   ├── example_data/          # everything else here (charades_ego, chatbot_arena, human_eval,
│   ├── charades_ego/           # mbpp, mt_bench, tsrbench, ...) holds loaders/configs for the 11
│   ├── chatbot_arena/            # benchmark datasets the data-gen pipeline can build from scratch —
│   ├── dcrouter_preprocessed/     # raw benchmark data itself is not vendored (would be huge)
│   ├── default_data/
│   ├── human_eval/
│   ├── mbpp/
│   ├── mt_bench/
│   ├── multimodal_tasks/
│   └── tsrbench/
├── notebooks/                # one folder per router: 01_<router>_training.ipynb + 02_..._inference.ipynb
├── tests/                     # NOT a conventional pytest suite — see router_pipeline.md and
│   ├── train_test/              # docs/metrics/repository_metrics.md's Tests section: only 8 of the
│   ├── inference_test/           # ~37 files under tests/ are pytest-collectible; train_test/ and
│   ├── test_plugin_system.py      # inference_test/ are standalone argparse scripts, one per router
│   ├── test_openclaw_http_tool_calls.py
│   └── test_websocket.py           # requires a live server on localhost:8000; not run in Phase 0/1
├── openclaw_router/          # the OpenClaw server implementation the CLI actually wires to
├── ComfyUI/                   # optional visual-pipeline custom nodes (needs external ComfyUI install)
├── scripts/                    # shell operational scripts + repo_metrics.py (this phase's addition)
├── docs/                        # this documentation tree (Phase 1's primary deliverable)
├── assets/                       # images/gifs for the README (not investigated — pure static assets)
├── .github/                       # CI: docs deployment only, no test/build CI (see high_level.md's
│                                    limitations and phase2_recommendations.md)
└── pyproject.toml                  # single source of truth for dependencies; setuptools build backend
```

## Why Directories Are Organized This Way

**[inference, primary]** The consistent pattern across `custom_routers/`, `custom_tasks/`, and
(differently) `llmrouter/saved_models/` is worth naming explicitly: **anything a user is expected
to add to or that gets generated at runtime lives outside the installed package** (`custom_routers/`,
`custom_tasks/` as siblings of `llmrouter/`), while the package itself (`llmrouter/`) stays a
closed, importable unit. This matches the plugin system's stated goal of not requiring
`llmrouter/` to be modified for extensions. The one place this pattern breaks down is
`saved_models/` — Milestone 5's `configuration_system.md` traces a **verified, reproducible bug**
(not a considered convention) that causes most trained models to land *inside* the package tree at
`llmrouter/saved_models/` rather than at the repo root, which is the opposite of the pattern this
section just described. See `configuration_system.md` for the full trace.

**[source]** `data/example_data/` is the only dataset directory with real files checked in — every
other `data/<benchmark>/` directory holds Python loaders/configs, confirmed by their small size
relative to `example_data/`'s multi-megabyte JSONL files (`data/example_data/routing_data/
default_routing_train_data.jsonl` is 60MB, per Phase 0's directory listing) and the `.gitignore`
entries `*.jsonl`, `data/tsrbench/datasets/`, `data/tsrbench/evaluation/results/` explicitly
excluding generated/downloaded data from those other directories.

## Directories Not Deep-Dived in Phase 1

`assets/` (static images/gifs, no code), `.github/` (single docs-deploy workflow, already read in
Phase 0), `ComfyUI/` (flagged in `component_diagram.md` as needing a dedicated pass if it becomes
a priority). These are noted for completeness, not silently omitted.
