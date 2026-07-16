# Phase 0 Report — Clone, Build, and Verify

Branch: `phase0/build-and-verify`
Date: 2026-07-15
Repo: https://github.com/ulab-uiuc/LLMRouter (commit `8efc75e`)

## 1. Environment Setup Guide

The README's documented path (`conda create -n llmrouter python=3.10`) doesn't work out of the
box on this machine — `conda` isn't installed. The system default is Python 3.14.5, which is too
new for this project's pinned scientific-computing stack (`torch-geometric`, `vllm==0.6.3` in the
optional extra). `pyenv` was already present with Python 3.10.20 installed, so a plain `venv` was
built from that interpreter instead of conda. Any Python 3.10/3.11 interpreter works equally well;
conda is not a hard requirement.

```bash
git clone https://github.com/ulab-uiuc/LLMRouter.git
cd LLMRouter
git checkout -b phase0/build-and-verify

# conda not available in this environment — used pyenv's 3.10.20 instead
$(pyenv root)/versions/3.10.20/bin/python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -e .          # base install — this is all Phase 0 exercised
pip install pytest        # not a project dependency, needed to run tests/
```

Base install took ~2 minutes and pulled ~1.3 GB into `.venv` (`torch`, `transformers`,
`torch-geometric`, `gradio`, etc.). The `router-r1` / `all` extras (`vllm==0.6.3`, pinned
`torch==2.4.0`) were **not** installed — they require a GPU and conflict with the `torch>=2.0`
base pin used everywhere else, so pulling them in on this CPU-only Mac would have downgraded
torch for no benefit. Not exercised in this phase.

No API keys were configured (`API_KEYS` unset) — by design, Phase 0 only needed to prove the
routing logic runs; nothing here calls out to a real LLM provider.

## 2. Dependency List

From `pyproject.toml`, base install (`pip install -e .`):

`torch>=2.0`, `transformers>=4.40`, `sentencepiece`, `numpy`, `pandas`, `scikit-learn`, `pyyaml`,
`tqdm`, `datasets`, `pydantic>=2.0`, `gradio>=4.0`, `litellm`, `peft`, `torch-geometric>=2.3`,
`scipy`, `protobuf`, `fastapi`, `uvicorn`, `websockets`, `httpx`.

Resolved versions actually installed (Python 3.10.20, macOS arm64): torch 2.13.0, transformers
5.14.0, torch-geometric 2.8.0, scikit-learn 1.7.2, gradio 6.20.0, litellm 1.92.0, fastapi 0.139.0,
pandas 2.3.3, numpy 2.2.6 — full pinned list is in `pip freeze` output, not reproduced here since
none of it is hand-pinned by the project beyond the floors in `pyproject.toml`.

Optional, not installed: `vllm==0.6.3` + `torch==2.4.0` + `openai` (extras `router-r1` / `all`,
GPU-only, needed for the `router_r1` router).

Dev-only, not a project dependency: `pytest` (installed manually to run `tests/`; the repo has no
`requirements-dev.txt` or test extra).

## 3. Directory Explanation

```
LLMRouter/
├── llmrouter/            # the installable package (pip install -e .)
│   ├── cli/               # `llmrouter` entrypoint: train / infer / chat / serve / list-routers
│   ├── models/             # one subpackage per router (knnrouter, svmrouter, graphrouter, ...),
│   │                        each with router.py (+ trainer.py where trainable) and a README
│   ├── data/               # data-generation pipeline (query extraction, embeddings, API calling)
│   ├── evaluation/         # scoring metrics per task/benchmark
│   ├── prompts/             # prompt templates per task
│   ├── serve/               # OpenClaw Router (OpenAI-compatible API server)
│   ├── utils/                # api_calling.py, embeddings, plugin discovery helpers
│   └── saved_models/          # NOT in the repo tree originally — created at train time (see §6)
├── custom_routers/        # plugin examples (randomrouter, thresholdrouter) + the plugin how-to
├── custom_tasks/          # example of registering a new task/metric
├── configs/
│   ├── model_config_train/  # one YAML per router, paired with the example dataset
│   └── model_config_test/    # matching inference-time configs
├── data/example_data/      # the only dataset checked into the repo — query/routing data +
│   │                          precomputed embeddings, small enough to train/infer without
│   │                          running the full data-generation pipeline
│   └── (charades_ego, chatbot_arena, human_eval, mbpp, mt_bench, tsrbench, ...) — loaders/configs
│        for the 11 benchmark datasets the data pipeline can build from scratch; raw data itself
│        is not vendored
├── notebooks/              # one folder per router with a training + inference .ipynb walkthrough
├── tests/                  # see §5 — not a conventional pytest suite (see Known Issues)
├── openclaw_router/         # OpenAI-compatible server config + docs for the OpenClaw integration
├── ComfyUI/                  # custom nodes for the optional ComfyUI visual interface
├── scripts/                  # shell helpers (e.g. start-openclaw.sh)
└── pyproject.toml            # single source of truth for dependencies; setuptools build backend
```

## 4. Build Verification

- `pip install -e .` — succeeded, no errors.
- `import llmrouter` — succeeds.
- `llmrouter --help` — prints the expected subcommand list (`train`, `infer`, `chat`,
  `list-routers`, `version`, `serve`).
- `llmrouter list-routers` — enumerates **25** inference routers and **21** trainable routers,
  confirming the plugin/model registry (including the two example custom routers,
  `randomrouter` and `thresholdrouter`) wires up correctly.

## 5. Test Suite

`tests/` is **not** a conventional pytest suite. Only two files use `test_*` functions/classes
that pytest can actually run:

| File | Result |
|---|---|
| `tests/test_plugin_system.py` (3 tests) | ✅ pass |
| `tests/test_openclaw_http_tool_calls.py` (5 tests) | ✅ pass |

**8/8 passed.**

The rest — `tests/train_test/*.py` and `tests/inference_test/*.py` (one file per router) — are
standalone scripts (`argparse` + `if __name__ == "__main__"`), not pytest tests. Running
`pytest tests/` as-is fails at the collection stage:

- **Module name collisions**: `train_test/` and `inference_test/` both contain e.g.
  `test_knnrouter.py`, and neither directory has an `__init__.py`, so pytest's rootdir-relative
  import machinery collides. This is a pre-existing repo/test-layout issue, not an environment
  problem — worked around here by invoking each script directly with `python <file>` instead of
  through pytest.
- Two files fail to import outright regardless of the above (see Known Issues #1).

Given the layout, "run existing tests" for the router-specific scripts was done by executing each
script directly. Results:

| Router | Train | Notes |
|---|---|---|
| knnrouter | ✅ | |
| svmrouter | ✅ | |
| mfrouter | ✅ | 5 epochs, loss 0.38→0.28 |
| mlprouter | ✅ | 100 epochs, train acc → 0.96 |
| elorouter | ✅ | overflow RuntimeWarning during fit, non-fatal |
| graphrouter | ✅ | GNN, 100 epochs on CPU |
| automix_router | ❌ | needs gated HF model `meta-llama/Llama-3.2-1b` (external, not a bug) |
| causallm_router | ❌ | needs gated HF model `meta-llama/Llama-2-7b-hf`; script also hardcodes `device="cuda"` |
| dcrouter (routerdc) | ❌ | **real bug**, see Known Issues #2 |
| hybrid_llm | ❌ | **real bug**, see Known Issues #3 |
| gmtrouter | ❌ | **real bug**, see Known Issues #4 |
| tsrouter | ❌ | needs sibling `../TSRouter` repo checked out (external dependency, not vendored) |
| knnmultiroundrouter / llmmultiroundrouter | n/a | script itself fails to import, see Known Issues #1 |
| router_r1 | not attempted | requires GPU + `vllm==0.6.3` extra, out of scope for this CPU box |
| smallest_llm / largest_llm | n/a (no trainer) | inference-only, verified below |

## 6. Exit Criteria

- **Install successfully** — ✅ `pip install -e .` clean.
- **Start successfully** — ✅ `llmrouter --help` / `llmrouter list-routers`.
- **Execute sample inference** — ✅ `llmrouter infer --router knnrouter --config
  configs/model_config_test/knnrouter.yaml --query "..." --route-only` returns a routed model
  name. Also smoke-tested `smallest_llm`, `largest_llm`, and the custom `randomrouter` plugin —
  all route correctly.
- **Execute sample training** — ✅ `llmrouter train --router knnrouter --config
  configs/model_config_train/knnrouter.yaml --device cpu` trains and pickles a model
  (also verified for svm/mf/mlp/elo/graph routers, see §5).
- **Execute sample routing** — ✅ Full routing pipeline (embed query → select model → call LLM
  API) exercised end-to-end via `llmrouter infer` without `--route-only`; it correctly reaches the
  API-call step and fails with a clean, expected error (`API_KEYS environment variable is not
  set`) since no key was configured — confirms the routing logic itself is correct up to the
  external API boundary.
- **Pass all existing tests** — ⚠️ Partial. The two real pytest files pass 8/8. The
  per-router scripts aren't pytest tests at all (see §5); of the 13 that could meaningfully be
  exercised, 6 ran clean, 4 hit external/credential requirements outside this phase's control, and
  3 surfaced genuine bugs (below).

Overall: the project **installs, starts, and runs** as intended on the happy path (KNN/SVM/MF/MLP/
Elo/Graph routers, baseline routers, custom plugin routers, inference, training, and the OpenClaw
HTTP layer). A handful of routers have real bugs or undocumented external dependencies — logged
below per the "fix environment issues only if required, do not modify architecture" instruction;
none were patched.

## 7. Known Issues

1. **Multi-round routers aren't exported from the package.** `llmrouter/models/__init__.py` never
   imports `KNNMultiRoundRouter` / `LLMMultiRoundRouter` (no entry at all, not even in a
   `try/except`), even though both are fully registered and working through the CLI (which imports
   them directly from `llmrouter.models.knnmultiroundrouter.router` /
   `.llmmultiroundrouter.router`, bypassing the package `__init__`). The existing test scripts
   `tests/{train,inference}_test/test_knnmultiroundrouter.py` and
   `tests/inference_test/test_llmmultiroundrouter.py` do `from llmrouter.models import
   KNNMultiRoundRouter`, which raises `ImportError` — and also breaks `pytest tests/` collection
   for the entire directory. The CLI path works fine (`llmrouter infer --router
   knnmultiroundrouter ...`); only the direct-import path is broken.

2. **`dcrouter` (RouterDC) crashes on CPU with a dtype mismatch.**
   `llmrouter/models/routerdc/dcmodel.py:82`, `compute_similarity`, does `input1 @ input2.T` where
   one tensor is `float16` and the other `float32` → `RuntimeError: expected m1 and m2 to have the
   same dtype, but got: c10::Half != float`. Looks like a half-precision path that assumes GPU
   autocast/fp16 weights, not guarded for CPU-only training (`--device cpu`).

3. **`hybrid_llm`'s shipped config references a model absent from the example dataset.**
   `configs/model_config_train/hybrid_llm.yaml` sets `large: mixtral-8x22b-instruct-v0.1`, but
   `_create_training_dataset` in `llmrouter/models/hybrid_llm/router.py:119` does
   `pivot.dropna(subset=[small, large])` against the example routing data, which raises
   `KeyError: ['mixtral-8x22b-instruct-v0.1']` — that model name isn't a column in
   `data/example_data/routing_data/default_routing_train_data.jsonl`. Either the config or the
   example data is out of sync.

4. **`gmtrouter` fails to construct.** `GMTRouter.__init__` raises `MetaRouter.__init__() missing 1
   required positional argument: 'model'` — the subclass isn't passing `model=` through to
   `MetaRouter.__init__` (the pattern every other router follows, e.g. see the README's own
   `MyRouter` example: `super().__init__(model=model, yaml_path=yaml_path)`). Router is
   unusable as shipped with the example config.

5. **`tsrouter` depends on an unvendored sibling repo.** `TSRouter.__init__` reads
   `../TSRouter/configs/config.yaml` relative to the LLMRouter checkout (i.e. it expects
   `ulab-uiuc/TSRouter` or `tianyi-lab/TSRouter` cloned next to this repo). Not mentioned in the
   top-level README installation steps — only discoverable by hitting the `FileNotFoundError`.
   Likely intentional (TSRouter is a separate open-source project per the README's acknowledgments
   section) but undocumented as a prerequisite.

6. **Gated-model routers need HF auth, not documented as a prerequisite.** `automix_router`
   (`meta-llama/Llama-3.2-1b`) and `causallm_router` (`meta-llama/Llama-2-7b-hf`) both call
   `AutoTokenizer.from_pretrained(...)` against gated Meta repos with no `HF_TOKEN` guidance
   anywhere in the README's installation or router-specific docs. `causallm_router`'s own test
   script additionally hardcodes `device="cuda"` (`tests/train_test/test_causallm_router.py:31`),
   so it wouldn't run on a CPU-only machine even with a valid token.

7. **Trained models save relative to the installed package, not the working directory.**
   `save_model_path` / `load_model_path` in the YAML configs (e.g.
   `saved_models/knnrouter/knnrouter.pkl`) resolve relative to the `llmrouter` package's own
   install location (here, the editable-install source tree,
   `llmrouter/saved_models/...`), *not* relative to `cwd` or the repo root. This is internally
   consistent — train and infer agree — so it isn't a functional bug, just a non-obvious
   convention worth knowing before assuming a `saved_models/` at repo root is where models land.

8. **No conda on this machine; README's only documented install path assumes it.** Substituted
   pyenv + venv (Python 3.10.20) — works identically, but worth noting since the README doesn't
   mention a non-conda path.

9. **`tests/` has no `__init__.py` in `train_test/`/`inference_test/`, breaking `pytest tests/`
   collection** even before considering issue #1 — see §5. Not a training/inference bug, purely a
   pytest-layout gap (duplicate basenames across two sibling dirs pytest tries to import as the
   same top-level module).

No architecture, source, or config files were modified to work around any of the above — all
workarounds (per-file execution instead of `pytest tests/`, skipping GPU/gated-model routers) were
applied only at the invocation level, per Phase 0 scope.
