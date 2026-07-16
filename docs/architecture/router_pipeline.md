# Router Pipeline

See `high_level.md` for the verification-marker legend.

## Router Lifecycle Overview

Every router, regardless of algorithm, goes through the same four stages when invoked via the CLI:

1. **Registry lookup** — the CLI resolves `--router <name>` against `ROUTER_REGISTRY` (inference)
   or `ROUTER_TRAINER_REGISTRY` (training), both plain module-level dicts assembled from hardcoded
   imports + optional `try/except`-guarded imports + plugin-discovered entries. See
   `plugin_architecture.md` for exactly how this dict gets built.
2. **Construction** — `RouterClass(yaml_path)`. This runs `MetaRouter.__init__`
   (directly, or via the subclass's own `__init__` which must call `super().__init__(model=...,
   yaml_path=...)` — see `class_relationships.md` for what happens when a subclass gets this
   wrong), which loads the YAML config and, via `DataLoader`, attaches dataset fields onto `self`.
3. **Train or infer** — for training: `TrainerClass(router=router_instance, device=...)` then
   `.train()`. For inference: `router_instance.route_single(...)` or `.route_batch(...)`, optionally
   followed by an API call to actually invoke the selected LLM (route-only skips this step).
4. **Output** — training prints progress and pickles/saves the model; inference returns/prints a
   JSON result (or, for multi-round routers, a full generated response — see below).

## Sequence Diagram: CLI Execution

```mermaid
sequenceDiagram
    participant Shell as User (shell)
    participant Main as router_main.py
    participant Train as router_train.py
    participant Infer as router_inference.py
    participant Router as XRouter (MetaRouter subclass)
    participant Trainer as XTrainer (BaseTrainer subclass)

    Shell->>Main: llmrouter train --router knnrouter --config ... --device cpu
    Main->>Train: train_router(router_name, config_path, device, verbose)
    Train->>Train: lookup ROUTER_TRAINER_REGISTRY[router_name]
    Train->>Router: RouterClass(yaml_path)
    Router->>Router: MetaRouter.__init__: load YAML, DataLoader.load_data(cfg, self)
    Router-->>Train: router instance
    Train->>Trainer: TrainerClass(router=router, device=device)
    Train->>Trainer: trainer.train()
    Trainer-->>Train: model trained + saved
    Train-->>Main: success
    Main-->>Shell: "Training completed for <router>!"

    Shell->>Main: llmrouter infer --router knnrouter --config ... --query "..." [--route-only]
    Main->>Infer: load_router(...), route_query(...) / infer_query(...)
    Infer->>Infer: lookup ROUTER_REGISTRY[router_name]
    Infer->>Router: RouterClass(yaml_path)
    Router-->>Infer: router instance (model+data loaded)
    Infer->>Router: route_single({"query": ...})
    Router-->>Infer: {"model_name": ..., ...}
    alt --route-only
        Infer-->>Main: routing decision JSON, no API call
    else full inference
        Infer->>Infer: call_api(request) -- llmrouter/utils/api_calling.py
        Infer-->>Main: {"success": true/false, "response"/"error": ...}
    end
    Main-->>Shell: JSON result to stdout
```

**Special-cased inference paths, confirmed at `llmrouter/cli/router_inference.py`:** routers in
`MULTI_ROUND_ROUTERS` (`knnmultiroundrouter`, `llmmultiroundrouter`, line 106-109) have their
*entire* pipeline — routing decision AND the actual model call — inside `route_single`/
`route_batch` itself, so `infer_query` returns their result directly rather than making a separate
`call_api` call afterward. Routers in `ROUTERS_REQUIRING_SPECIAL_ARGS` (`router_r1`/`router-r1`,
line 112-115) require `api_key`/`api_base` pulled from `hparam` in the YAML config rather than the
standard `API_KEYS` environment variable, and fail with a specific error
(`"RouterR1 requires api_key and api_base in yaml config"`) rather than the generic
`API_KEYS environment variable is not set` if missing.

## Registry: Built-in vs. Plugin Routers

Covered in full in `plugin_architecture.md`'s "Registration" section — `ROUTER_REGISTRY` is
assembled in three layers (hardcoded always-available imports, conditionally-available imports
guarded by `try/except`, then plugin-discovered entries merged in last, so a plugin with the same
name as a built-in router silently overrides it).

## Config-Path Resolution

Summarized here, fully traced in `configuration_system.md`: relative paths inside a router's YAML
config (`data_path.*`, `model_path.*`) do **not** all resolve the same way. `data_path` entries
resolve correctly to the actual repo root (via `MetaRouter`'s `DataLoader`). Most routers'
`save_model_path`/`load_model_path` resolve one directory level too shallow, landing inside
`llmrouter/saved_models/` instead of a repo-root `saved_models/` — this is a **verified,
reproducible bug in each trainer's own path computation**, not an intentional convention. See
`configuration_system.md` for the full per-router trace.

---

## Per-Router Documentation

Every router below follows the same 12-field template. "Verified" in the Limitations field means
Phase 0 or this Phase 1 session actually ran the router (training and/or inference); "Not
attempted" means neither phase exercised it (documented from source only).

### knnrouter (`KNNRouter` / `KNNRouterTrainer`)

- **Purpose:** Route each query to the LLM whose historically-best-performing queries are most
  similar to it.
- **Algorithm:** K-Nearest Neighbors classification (`sklearn.neighbors.KNeighborsClassifier`)
  over Longformer query embeddings [source: `llmrouter/models/knnrouter/router.py:1-21`].
- **Training Flow:** `KNNRouterTrainer.train()` fits the KNN classifier on
  `(query_embedding, best_model_label)` pairs derived from the training routing data, then pickles
  it.
- **Inference Flow:** Embed the incoming query (Longformer), call the fitted classifier's
  `predict`, return the predicted model name; falls back to random selection if no trained model
  pickle is found at `load_model_path` [source: class docstring, `router.py:19-21`].
- **Inputs:** `query_embedding_data`, `routing_data_{train,test}`, `llm_data`,
  `llm_embedding_data` (all via `data_path` in YAML).
- **Outputs:** Pickled `KNeighborsClassifier` (`.pkl`); at inference, a routed model name.
- **Configuration:** `configs/model_config_{train,test}/knnrouter.yaml` — `hparam.n_neighbors`
  (default 5, "the most important parameter" per the config's own comment), `weights`,
  `algorithm`, `metric`.
- **Dependencies:** `scikit-learn`, `transformers` (Longformer embeddings, downloaded from
  HuggingFace Hub on first use).
- **Complexity:** O(n) query-time lookup with sklearn's default `algorithm="auto"` on this
  dataset's size (falls back to brute-force for small n; ball/kd-tree for larger n).
- **Advantages:** Simple, fast to train (~9s on this dataset/CPU, Phase 0-verified), no GPU
  required, interpretable (nearest historical queries).
- **Limitations:** **Verified working** (Phase 0 + Milestone 0 baseline, both training and
  route-only inference). Quality bounded by embedding quality and neighbor count; no notion of
  cost/latency tradeoffs unless folded into the label itself.
- **Potential Improvements:** Distance-weighted voting is already supported (`weights: "uniform"`
  vs `"distance"` in config) but not benchmarked against each other in this repo.

### svmrouter (`SVMRouter` / `SVMRouterTrainer`)

- **Purpose:** Same routing goal as knnrouter, different classifier.
- **Algorithm:** Support Vector Classification (`sklearn.svm.SVC`) over Longformer query
  embeddings [source: `llmrouter/models/svmrouter/router.py:1-11`].
- **Training Flow:** Fit `SVC` on the same `(embedding, label)` pairs as knnrouter.
- **Inference Flow:** Embed query, `SVC.predict`.
- **Inputs/Outputs:** Same shape as knnrouter.
- **Configuration:** `configs/model_config_{train,test}/svmrouter.yaml`.
- **Dependencies:** `scikit-learn`, `transformers`.
- **Complexity:** Training O(n²) to O(n³) typical for SVC; inference O(support_vectors × d).
- **Advantages:** Can capture non-linear decision boundaries (kernel trick) that KNN can't.
- **Limitations:** **Verified working** (Phase 0: trained cleanly). Training complexity scales
  worse than KNN as data grows.
- **Potential Improvements:** Kernel/hyperparameter sweep isn't automated in this repo.

### mfrouter (`MFRouter` / `MFRouterTrainer`)

- **Purpose:** Learn latent-space compatibility between queries and models.
- **Algorithm:** Bilinear Matrix Factorization (`BilinearMF`, a small `nn.Module` — query embedding
  and model embedding each projected into a shared latent space, scored via a bilinear form)
  [source: `llmrouter/models/mfrouter/router.py:13-17`].
- **Training Flow:** PyTorch epoch loop (5 epochs against this dataset — Phase 0-verified,
  loss 0.38 → 0.28) minimizing a supervised loss over observed (query, model, performance) triples.
- **Inference Flow:** Forward pass through the fitted bilinear model, argmax over candidate models.
- **Inputs:** Same routing/embedding data as knnrouter/svmrouter.
- **Outputs:** Saved PyTorch model state.
- **Configuration:** `configs/model_config_{train,test}/mfrouter.yaml`; batch size, epoch count in
  `hparam`.
- **Dependencies:** `torch`.
- **Complexity:** O(d) per query at inference (one bilinear form evaluation per candidate model);
  training O(epochs × batches × d).
- **Advantages:** Learns a genuine embedding space jointly for queries and models, unlike KNN/SVM
  which only embed queries.
- **Limitations:** **Verified working** (Phase 0: 5-epoch training completed, loss decreased
  monotonically).
- **Potential Improvements:** Only 5 epochs by default — not validated whether this under- or
  over-fits on larger datasets.

### mlprouter (`MLPRouter` / `MLPTrainer`)

- **Purpose:** Same routing goal, higher-capacity classifier.
- **Algorithm:** A custom PyTorch MLP (`MLPClassifierNN`) rather than sklearn's `MLPClassifier` —
  the module docstring explicitly states the reason: "Replaces sklearn MLPClassifier to enable CUDA
  support" [source: `llmrouter/models/mlprouter/router.py:13-15`] — one of the few places in the
  repo where a design choice is stated directly rather than inferred.
- **Training Flow:** Epoch loop over query embeddings → predicted best model (Phase 0-verified:
  100 epochs, accuracy climbed 0.59 → 0.96).
- **Inference Flow:** Forward pass, argmax over output logits.
- **Inputs/Outputs:** Same as knnrouter/svmrouter/mfrouter.
- **Configuration:** `configs/model_config_{train,test}/mlprouter.yaml`; `hparam` specifies hidden
  layer sizes (`[128, 64]` observed in Phase 0's run), learning rate, epoch count.
- **Dependencies:** `torch`.
- **Complexity:** O(d·h1 + h1·h2 + h2·k) per forward pass (d=embedding dim, h1/h2=hidden sizes,
  k=number of candidate models).
- **Advantages:** GPU-capable (the explicit reason for its existence over sklearn's MLP);
  highest observed training accuracy among the classical-ML routers in Phase 0 (0.96).
- **Limitations:** **Verified working.** 100-epoch accuracy curve in Phase 0 showed some
  non-monotonic wobble (0.9544 at epoch 80, up to 0.9597 at epoch 100) suggestive of mild
  overfitting risk, not investigated further in this repo.
- **Potential Improvements:** No early stopping or validation-set monitoring visible in the
  training loop from the Phase 0 output (only training accuracy printed).

### elorouter (`EloRouter` / `EloRouterTrainer`)

- **Purpose:** Rank candidate models by a single global Elo rating rather than per-query
  similarity.
- **Algorithm:** Elo rating system (as used for chess/competitive rankings), updated from pairwise
  win/loss outcomes derived from the training data [source: `llmrouter/models/elorouter/router.py:
  11-14`, "selects the model with the highest Elo score"].
- **Training Flow:** Iterate over pairwise comparisons, update each model's Elo score. Phase 0
  observed `RuntimeWarning: overflow encountered in matmul` during a related `sklearn` linear-loss
  step in the same run — non-fatal, but worth noting as a numerical-stability rough edge.
- **Inference Flow:** No per-query computation beyond looking up the highest current Elo score
  among candidates — this is why it's the only trainer (besides the baselines) with O(1) inference.
- **Inputs:** Routing data with pairwise or ranked outcomes.
- **Outputs:** A dict/pickle of per-model Elo scores.
- **Configuration:** `configs/model_config_{train,test}/elorouter.yaml`.
- **Dependencies:** None beyond `numpy`/`sklearn` (used for the pairwise regression step observed
  in the overflow warning).
- **Complexity:** O(1) per query at inference (single max lookup over precomputed scores); O(pairs)
  at training.
- **Advantages:** Extremely cheap at inference; scores are globally comparable and interpretable.
- **Limitations:** **Verified working** (Phase 0: trained and saved successfully despite the
  overflow warning). Query-content-independent — it will always pick the same "best" model
  regardless of the specific query, unlike every embedding-based router above.
- **Potential Improvements:** Investigate/fix the `RuntimeWarning: overflow encountered in matmul`
  — it didn't fail the run but signals the underlying regression step may be numerically unstable
  on some inputs.

### smallest_llm (`SmallestLLM`, no trainer) / largest_llm (`LargestLLM`, no trainer)

- **Purpose:** Cost/capability-extremity baselines — always route to the smallest or largest
  available model.
- **Algorithm:** Parse each candidate's `size` field (e.g. `"7B"`, `"512M"`) via a shared
  `parse_size()` helper into a numeric value, then pick the min (`SmallestLLM`) or max
  (`LargestLLM`) [source: both `router.py` files define an identical `parse_size` function —
  genuine code duplication, not shared via `llmrouter.utils`, confirmed by comparing both files'
  first 20 lines].
- **Training Flow:** None — `llmrouter list-routers`'s "Routers NOT available for training" section
  confirms both explicitly, with reason "does not require training."
- **Inference Flow:** Parse all candidate sizes once, return the extremal model name for every
  query (query-content-independent, same tradeoff as elorouter).
- **Inputs:** `llm_data` (candidate list with `size` fields).
- **Outputs:** A fixed model name.
- **Configuration:** `configs/model_config_test/{smallest_llm,largest_llm}.yaml` (no train config —
  none needed).
- **Dependencies:** None beyond stdlib string parsing.
- **Complexity:** O(m) where m = number of candidates, computed once.
- **Advantages:** Zero training cost, trivially predictable behavior — useful as an evaluation
  floor/ceiling baseline for comparing the learned routers against.
- **Limitations:** **Verified working** (Milestone 0 baseline re-check equivalent in Phase 0:
  `smallest_llm`/`largest_llm` route-only inference both returned the expected extremal model).
  Ignores query content entirely by design.
- **Potential Improvements:** The duplicated `parse_size` function between the two files is a
  straightforward DRY cleanup — move it to `llmrouter/utils/`.

### randomrouter (`RandomRouter` / `RandomRouterTrainer`, plugin example)

- **Purpose:** Baseline that ignores query content and picks uniformly at random; doubles as the
  canonical minimal example of the plugin interface.
- **Algorithm:** `random.choice` over available LLM names [source:
  `custom_routers/randomrouter/router.py:1-9`, module docstring].
- **Training Flow:** `RandomRouterTrainer` exists but there's nothing meaningful to fit — likely a
  no-op or seed-setting step **[inference — not read in full this session; the router's own
  docstring only documents the inference side]**.
- **Inference Flow:** `random.choice(available_models)`, optionally seeded via `hparam.seed`.
- **Inputs:** `llm_data` only.
- **Outputs:** A randomly selected model name.
- **Configuration:** `custom_routers/randomrouter/config.yaml`.
- **Dependencies:** None beyond stdlib `random`.
- **Complexity:** O(1).
- **Advantages:** Simplest possible baseline; also serves as living documentation for the plugin
  system (`plugin_architecture.md` references it directly).
- **Limitations:** **Verified working** (Phase 0: route-only inference succeeded, and this is also
  the router `openclaw_router`'s `LLMRouterAdapter` falls back to for any router name it can't
  resolve — see `high_level.md`).
- **Potential Improvements:** None — it's intentionally minimal.

---

### automix (`AutomixRouter` / `AutomixRouterTrainer`)

- **Purpose:** Decide, per query, whether a small model's answer is trustworthy enough or whether
  to escalate to a larger model — a "self-verification then escalate" strategy rather than a
  single upfront choice.
- **Algorithm:** Based on the AutoMix paper (README acknowledgments cite arXiv:2310.12963);
  implementation uses a causal LM (`meta-llama/Llama-3.2-1b` in the default config) to
  self-verify the small model's response [source: Phase 0 traceback showed
  `AutoTokenizer.from_pretrained(..., "meta-llama/Llama-3.2-1b", ...)` being invoked during
  `AutomixRouter` construction].
- **Training Flow / Inference Flow:** Not observed successfully in either phase — see Limitations.
- **Inputs:** Query, small-model response, verifier LM.
- **Outputs:** Escalate-or-not decision, final selected model.
- **Configuration:** `configs/model_config_{train,test}/automix.yaml`.
- **Dependencies:** `transformers`, a **gated** HuggingFace model
  (`meta-llama/Llama-3.2-1b`) requiring authenticated access.
- **Complexity:** Not assessed — construction never completed in either phase.
- **Advantages:** **[inference]** Two-stage verify-then-escalate should in principle be
  cost-efficient (cheap model handles easy queries, expensive verification/escalation only when
  needed) — this is the paper's stated contribution, not something re-derived from this repo's
  code.
- **Limitations:** **Not verified working — real blocker, not a bug.** `pip install -e .`'s base
  install doesn't include `huggingface_hub` authentication; `meta-llama/Llama-3.2-1b` returns
  `401` without a token with repo access (Phase 0, this session did not re-attempt since the
  blocker is environmental/credential-based, not code-based).
- **Potential Improvements:** Document the gated-model requirement in the README's installation
  section rather than only discoverable via a runtime 401.

### causallm_router (`CausalLMRouter` / `CausalLMTrainer`)

- **Purpose:** Use a causal language model itself (rather than a classifier over embeddings) to
  make the routing decision.
- **Algorithm:** Fine-tune/prompt a causal LM (`meta-llama/Llama-2-7b-hf` in the default config) to
  output a routing decision [source: Phase 0 traceback: `AutoTokenizer.from_pretrained(...,
  "meta-llama/Llama-2-7b-hf")`].
- **Training Flow / Inference Flow:** Not observed successfully — blocked before reaching either.
- **Inputs:** Query text directly (no separate embedding step needed if the LM itself encodes it).
- **Outputs:** Routing decision (and potentially generated text, depending on prompting strategy —
  **[inference]**, not confirmed since construction never completed).
- **Configuration:** `configs/model_config_{train,test}/causallm_router.yaml`.
- **Dependencies:** `transformers`, gated HuggingFace model `meta-llama/Llama-2-7b-hf`.
- **Complexity:** Not assessed.
- **Advantages:** **[inference]** Could in principle use richer contextual understanding than a
  fixed embedding, at higher compute cost.
- **Limitations:** **Not verified working.** Same gated-model blocker as `automix`. Additionally,
  `tests/train_test/test_causallm_router.py:31` hardcodes `device="cuda"` regardless of what the
  CLI's `--device` flag would resolve to — so even with a valid HF token, this specific test script
  would fail outright on a CPU-only machine (source-confirmed this session, not just inferred from
  the Phase 0 traceback).
- **Potential Improvements:** Fix the hardcoded `device="cuda"` in the test script; document the
  gated-model requirement.

### routerdc / dcrouter (`DCRouter` / `DCTrainer`)

- **Purpose:** Route via Dual Contrastive learning — learn representations that pull a query
  close to its best-performing model and push it away from worse ones.
- **Algorithm:** RouterDC (README acknowledgments cite arXiv:2409.19886, NeurIPS 2024). Uses a
  learned similarity function (`compute_similarity`, `llmrouter/models/routerdc/dcmodel.py:82`)
  between query hidden states and per-model embeddings.
- **Training Flow:** `DCTrainer.train()` computes contrastive loss over `(query, model_embeddings)`
  batches. **Fixed in Phase 2** (was: crashed on CPU-only machines) — see Limitations.
- **Inference Flow:** `route_batch` computes similarity scores and selects the top match
  [source: `dcmodel.py:82`, `router.py:185-208` per the `class_relationships.md`/component
  research pass].
- **Inputs:** Query text, per-model embeddings, `hparam.temperature`.
- **Outputs:** Trained similarity model; at inference, a routed model name.
- **Configuration:** `configs/model_config_{train,test}/dcrouter.yaml` **(correction, Phase 2: the
  actual filename is `dcrouter.yaml`, not `routerdc.yaml` as Phase 1 stated — verified by directory
  listing)**; the router class is registered under both `dcrouter` and `routerdc` aliases
  (`router_inference.py:69-70`), which is where Phase 1's filename assumption came from.
- **Dependencies:** `torch`, `transformers` (real backbone: `microsoft/mdeberta-v3-base`).
- **Complexity:** Real end-to-end training exercised in Phase 2 (previously never completed on this
  machine) — dominant per-step cost is the DeBERTa backbone's forward/backward pass over
  512-token padded sequences (measured: DCRouter construction itself is fast, ~3s; a single real
  training step is 10+ minutes on this CPU-only machine regardless of dataset/batch size, since
  cost is dominated by sequence length through the transformer, not sample count — see
  `phase2_completion_report.md`'s testing-isolation notes).
- **Advantages:** **[inference]** Contrastive objectives typically produce better-separated
  embedding spaces than plain classification losses for this kind of "pick the best of k" task —
  general ML reasoning, not confirmed against this specific implementation's results.
- **Limitations:** **Fixed in Phase 2** (was verified broken in Phase 0/1). Root cause confirmed at
  the exact line: `compute_similarity` (`dcmodel.py:82`) did `input1 @ input2.T` where `input1`
  (the backbone's hidden state) is `float16` and `input2` (`self.embeddings.weight`, the learnable
  per-LLM embedding table) is `float32`, raising `RuntimeError: expected m1 and m2 to have the same
  dtype, but got: c10::Half != float` — confirmed via runtime traceback that `input1` specifically
  is the fp16 tensor. Fixed by promoting both tensors to their common (higher-precision) dtype via
  `torch.promote_types` before the matmul, rather than truncating the trainable embeddings to
  fp16. **Separately documented implementation constraint (not a bug)**: `DCTrainer.loss_func`'s
  optional cluster-contrastive loss term (`cluster_loss_weight > 0`) requires multiple distinct
  clusters represented within a batch to form valid contrastive pairs — a batch drawn from too
  small or too homogeneous a data slice will fail in `compute_cluster_loss` with `RuntimeError:
  stack expects a non-empty TensorList`. This is a real precondition of that loss term, unrelated
  to the dtype fix, discovered while designing a bounded regression test (see
  `phase2_completion_report.md`).
- **Potential Improvements:** Addressed by the Phase 2 fix. Remaining: `compute_cluster_loss`
  could raise a clearer error naming the insufficient-cluster-diversity condition instead of a raw
  `torch.stack` failure.

### hybrid_llm (`HybridLLMRouter` / `HybridLLMTrainer`)

- **Purpose:** Probabilistically route between exactly two models (a "small" and a "large" one)
  based on a learned threshold.
- **Algorithm:** Hybrid LLM routing (README cites arXiv:2404.14618, ICLR 2024) — probabilistic mode.
  **Correction (Phase 2, supersedes the Phase 1 entry below):** `small`/`large` are **not** static
  YAML config values. `_resolve_small_large()` (`llmrouter/models/hybrid_llm/router.py:71-90`)
  computes them dynamically at construction time by parsing `size` strings from every candidate in
  `llm_data` and picking the min/max by parsed size — there is no `hparam.small`/`hparam.large`
  YAML key at all. Phase 1's original entry (below, preserved for the record) inferred these were
  config values from the printed log line alone, without reading `_resolve_small_large`'s actual
  implementation.
- **Training Flow:** `_create_training_dataset` (`llmrouter/models/hybrid_llm/router.py:119`) does
  `pivot.dropna(subset=[small, large])` against the routing data to build a training set of
  (query, small-model-performance, large-model-performance) rows.
- **Inference Flow:** Standard `route_single`/`route_batch` once trained — not separately verified
  in Phase 1 (blocked upstream by the training-time crash); training now succeeds in Phase 2 (see
  Limitations), inference was not separately re-verified this phase.
- **Inputs:** Two named candidate models' performance columns in the routing data.
- **Outputs:** Trained threshold/probability model; at inference, a binary choice between the two
  configured models.
- **Configuration:** `configs/model_config_{train,test}/hybrid_llm.yaml` — no `hparam.small`/
  `hparam.large` keys exist (see Algorithm correction above); `small`/`large` are derived from
  `data_path.llm_data`.
- **Dependencies:** `pandas` (the `pivot`/`dropna` operations).
- **Complexity:** Not assessed beyond the data-prep step.
- **Advantages:** **[inference]** Simpler than a full multi-way classifier when the real deployment
  choice is genuinely binary (e.g. "cheap model" vs. "expensive model").
- **Limitations:** **Fixed in Phase 2** (was verified broken in Phase 0/1). **Corrected root
  cause**: `_resolve_small_large()` picked the largest-by-size candidate from the *full* `llm_data`
  pool (`mixtral-8x22b-instruct-v0.1`) without checking whether that candidate actually has any
  recorded performance rows in `routing_data_train` — it doesn't in the shipped example dataset, so
  `pivot.dropna(subset=[small, large])` raised `KeyError: ['mixtral-8x22b-instruct-v0.1']`. This is
  **not** a config/data mismatch as Phase 1 concluded (there was no config value to mismatch) — it's
  a router logic gap: model selection never cross-checked data availability. Fixed by restricting
  the small/large candidate pool to models present in `routing_data_train` before picking the
  min/max by size (falls back to the unfiltered pool if that leaves fewer than 2 candidates, so
  configs that don't hit this edge case are unaffected). See `phase2_completion_report.md` for the
  fix commit.
- **Potential Improvements:** Addressed by the Phase 2 fix. Remaining: `_resolve_small_large`
  raising a clearer error (naming which candidates were excluded and why) instead of silently
  falling back would help future debugging if the filtered pool ever drops below 2 models.

---

**Phase 1 original entry (preserved for the record — see Algorithm/Limitations corrections above):**
Phase 1 stated the algorithm was "configured via `hparam.small`/`hparam.large` model names" and
that the bug's root cause was "the shipped default config's `hparam.large =
'mixtral-8x22b-instruct-v0.1'`... a config/data mismatch, not a logic bug in the router itself."
Phase 2's deeper read of `_resolve_small_large()` found no such config keys exist — the original
inference was reasonable given only the printed log line and traceback were available in Phase 1,
but it was incorrect once the actual source was read.

### graphrouter (`GraphRouter` / `GraphTrainer`)

- **Purpose:** Route via a graph neural network over a heterogeneous query/model graph.
- **Algorithm:** GNN-based routing (README cites arXiv:2410.03834, ICLR 2025), built on
  `torch_geometric`.
- **Training Flow:** `GraphTrainer` runs a standard GNN epoch loop; **verified working end-to-end**
  in Phase 0 (100 epochs on CPU, train_loss 2.375 → 0.346, best val_result 0.6398 at epoch 0 —
  notably the *best* validation result was the very first epoch, with the loss curve otherwise
  trending toward overfitting/plateau afterward — worth flagging even though the run succeeded).
- **Inference Flow:** `route_batch` (334 LOC — the single largest function among the routers,
  per `docs/metrics/repository_metrics.md`'s largest-functions table) — not deep-read line-by-line
  in Phase 1 given the time budget, but confirmed present and confirmed to execute without error
  during training's own internal validation pass.
- **Inputs:** `train_mask`/`valide_mask` tensors [source: `graph_nn.py:136-137`, note the
  **existing typo** `valide_mask` instead of `valid_mask`, confirmed via the `UserWarning` text
  emitted during Phase 0's run — this is a pre-existing naming typo in the shipped code, not
  introduced by this analysis], query/model graph structure.
- **Outputs:** Trained GNN weights; at inference, a routed model name.
- **Configuration:** `configs/model_config_{train,test}/graphrouter.yaml`.
- **Dependencies:** `torch-geometric`.
- **Complexity:** Not formally assessed (GNN complexity depends heavily on graph size/density) —
  practically, ~100 epochs completed in the Milestone 8 performance baseline's measured window on
  CPU with the example dataset.
- **Advantages:** Can model relationships between queries and models beyond independent embedding
  similarity (e.g. shared structure across similar queries).
- **Limitations:** **Verified working**, but the epoch 0-is-best validation curve observed in
  Phase 0 suggests the default 100-epoch schedule may not be well-tuned for this dataset size (no
  early stopping observed in the printed output).
- **Potential Improvements:** Fix the `valide_mask` → `valid_mask` naming typo (cosmetic, but shows
  up in a user-visible warning); consider early stopping given the observed epoch-0-best result.

### gmtrouter (`GMTRouter` / `GMTRouterTrainer`)

- **Purpose:** Personalized routing over multi-turn user interaction histories using a
  heterogeneous graph.
- **Algorithm:** GMTRouter (README cites arXiv:2511.08590) — HeteroGNN with 5 node types (User,
  Session, Query, LLM, Response) and 21 edge types, plus a cross-attention `PreferencePredictor`
  [source: `llmrouter/models/gmtrouter/router.py:1-40`, module + class docstrings].
- **Training Flow / Inference Flow:** Construction now succeeds (Phase 2 fix — see Limitations).
  Training reaches a separate, **pre-existing and distinct** data-availability error ("Training
  data not found at ./data/mt_bench/training_set.jsonl") — this is not the constructor bug and is
  out of Phase 2's scope (only Phase-1-verified issues were fixed; this data-file gap was not
  verified in Phase 1). `router.py`'s own `_load_pretrained_model`'s `model_checkpoint_path` also
  uses a separate, unresolved (CWD-relative, not project-root-relative) path mechanism, discovered
  during the Phase 2 fix but **not fixed**, since it's a different mechanism than the
  Phase-1-verified `project_root` off-by-one bug (see `configuration_system.md`) — flagged for a
  future phase.
- **Inputs:** A special JSONL conversation format with per-turn embeddings (documented in the
  class docstring, `router.py:33-50`) — **[inference]** this format is richer than the flat
  query/routing-data format every other router uses, since it needs multi-turn user history.
- **Outputs:** N/A at inference — training does not yet complete against the example environment
  (see Training Flow above).
- **Configuration:** `configs/model_config_train/gmtrouter.yaml`.
- **Dependencies:** `torch-geometric`.
- **Complexity:** Not assessed.
- **Advantages:** **[inference]** Only router in this repo designed around genuine
  cross-session personalization rather than a single query — matches its being grouped as a
  "Personalized Router" in the README's router table (alongside `personalizedrouter`).
- **Limitations:** **Fixed in Phase 2** (was verified broken in Phase 0/1). `GMTRouter.__init__`
  (`router.py:54-61`, pre-fix) called `super().__init__(yaml_path=yaml_path)` without passing
  `model=`, and `MetaRouter.__init__` requires `model` as a non-defaulted positional argument
  (`meta_router.py:26`) — this raised `TypeError: MetaRouter.__init__() missing 1 required
  positional argument: 'model'` on every construction attempt. Fixed by passing a placeholder
  `nn.Identity()` as `model=` (the real `GMTRouterModel` is built later, once graph data is
  available — matching the same lazy-model pattern `TSRouter` already uses in this codebase, not a
  new pattern invented for this fix). See Training Flow above for the separate, unfixed
  data-availability gap this surfaced.
- **Potential Improvements:** Fix the CWD-relative `model_checkpoint_path` in
  `_load_pretrained_model` (flagged, not fixed, per above) and document/provide the
  `data/mt_bench/training_set.jsonl` data dependency.

### personalizedrouter (`PersonalizedRouter` / `PersonalizedRouterTrainer`)

- **Purpose:** GNN-based personalized routing using explicit user features (as distinct from
  gmtrouter's multi-turn conversation graph).
- **Algorithm:** Graph-based user preference modeling (README cites arXiv:2511.16883).
- **Training Flow / Inference Flow:** **Not attempted in Phase 0 or Phase 1** — outside the
  routers exercised in either phase's time budget; no config was run.
- **Inputs / Outputs:** **[inference, not verified]** likely user feature vectors + query +
  candidate models, based on the README's one-line description; not confirmed by reading the
  implementation in Phase 1.
- **Configuration:** `configs/model_config_{train,test}/personalizedrouter.yaml`.
- **Dependencies:** `torch-geometric` (guarded import in `llmrouter/models/__init__.py`, confirmed
  present in the registry via `if PersonalizedRouter is not None:`,
  `router_inference.py:95-97`).
- **Complexity:** Not assessed.
- **Advantages:** Not assessed beyond the README's description.
- **Limitations:** **Not attempted** — flagged as a gap for a future phase to actually run, not
  claimed as either working or broken.
- **Potential Improvements:** N/A — recommend actually exercising this router before drawing
  conclusions about it.

### tsrouter (`TSRouter` / `TSRouterTrainer`)

- **Purpose:** Route time-series queries to the best (modality, model) pair — text LLM vs.
  visual/mixed VLM.
- **Algorithm:** 4-partite heterogeneous graph over task/query/modality/model nodes (README cites
  arXiv:2607.08940v1, and links a **separate repository**, `tianyi-lab/TSRouter`).
- **Training Flow / Inference Flow:** Fails at construction — see Limitations.
- **Inputs:** Time-series benchmark data (TSRBench), per the README.
- **Outputs:** N/A — not reached.
- **Configuration:** `configs/model_config_train/tsrouter.yaml`.
- **Dependencies:** `torch-geometric`, and — uniquely among all 18 built-in routers — an entirely
  **separate, unvendored sibling repository**.
- **Complexity:** Not assessed.
- **Advantages:** **[inference]** Only router in the repo addressing multimodal
  (time-series/visual) routing rather than pure-text — matches its "Multimodal Routers" category
  in the README's router table.
- **Limitations:** **Verified broken (environmental, not a code bug) — confirmed this session.**
  `TSRouter._build_ts_config` (`llmrouter/models/tsrouter/router.py:121`) does `open(config_path)`
  against `../TSRouter/configs/config.yaml` — i.e. it expects the separate `TSRouter` project
  cloned as a sibling directory to this repo (`~/dev/TSRouter/`, matching this session's actual
  directory layout at `~/dev/LLMRouter/`), which doesn't exist here. This is the one router whose
  "brokenness" is entirely an unmet, undocumented external prerequisite rather than a defect in
  LLMRouter's own code.
- **Potential Improvements:** Document the sibling-repo requirement in the README's installation
  section rather than only discoverable via a `FileNotFoundError` at runtime.

### knnmultiroundrouter (`KNNMultiRoundRouter` / `KNNMultiRoundRouterTrainer`)

- **Purpose:** Agentic, multi-round routing for tasks that need more than one model call (e.g.
  tool-use or multi-step reasoning), using KNN-style similarity for each round's decision.
- **Algorithm:** **[inference, not deep-read]** Likely applies the same KNN-over-embeddings idea as
  `knnrouter`, repeated per round with accumulated context — inferred from the name and category
  ("Agentic Routers" in the README) rather than confirmed by reading `router.py`'s full body in
  Phase 1's time budget.
- **Training Flow / Inference Flow:** **Not attempted in Phase 0 or 1.**
- **Inputs / Outputs:** Per `router_pipeline.md`'s CLI sequence diagram section above:
  `MULTI_ROUND_ROUTERS` membership means its entire response-generation pipeline (not just the
  routing decision) lives inside `route_single`/`route_batch` — confirmed structurally via
  `router_inference.py:106-109` and the special-cased handling at lines 310-330, even though the
  router's own internals weren't read line-by-line.
- **Configuration:** `configs/model_config_{train,test}/knnmultiroundrouter.yaml`.
- **Dependencies:** Same embedding stack as `knnrouter`, presumably — **[inference]**.
- **Complexity:** Not assessed.
- **Advantages:** Not assessed.
- **Limitations:** **Loading-path bug, fixed in Phase 2** (was verified broken in Phase 0/1) — see
  `plugin_architecture.md`'s "Known Gap." `from llmrouter.models import KNNMultiRoundRouter` used to
  fail with `ImportError` (not exported from `llmrouter/models/__init__.py`), even though `llmrouter
  infer --router knnmultiroundrouter` always worked via the CLI's direct-submodule-import path.
  Fixed by adding the missing `try/except`-guarded export to `llmrouter/models/__init__.py`,
  matching every other optional router's pattern.
- **Potential Improvements:** Addressed by the Phase 2 fix.

### llmmultiroundrouter (`LLMMultiRoundRouter`, no trainer)

- **Purpose:** Agentic, multi-round routing using an LLM's own reasoning to decide each round's
  model, rather than a trained classifier.
- **Algorithm:** **[inference, not deep-read]** LLM-based reasoning per round — inferred from the
  name/category; `llmmultiroundrouter/router.py` is the single largest router-specific file in the
  repo (691 LOC, 8th-largest module overall per `docs/metrics/repository_metrics.md`), and its
  `LLMMultiRoundRouter` class is the largest class in the repo (672 LOC) — a strong signal of
  substantial, non-trivial logic that a future phase should read in full before making detailed
  claims about its internals.
- **Training Flow:** None — `llmrouter list-routers` confirms "does not have a trainer
  implementation."
- **Inference Flow:** Same `MULTI_ROUND_ROUTERS` special-casing as `knnmultiroundrouter` (see
  above).
- **Inputs / Outputs:** Not confirmed in Phase 1 beyond the structural CLI-integration facts above.
- **Configuration:** `configs/model_config_test/llmmultiroundrouter.yaml` (test-only, no train
  config — consistent with having no trainer).
- **Dependencies:** **[inference]** Presumably `litellm`/`call_api` for the LLM reasoning calls,
  given every other LLM-invoking code path in the repo goes through `llmrouter/utils/api_calling.py`
  — not confirmed by reading this file specifically.
- **Complexity:** Not assessed.
- **Advantages:** Not assessed.
- **Limitations:** Same import-path bug as `knnmultiroundrouter`, **fixed in Phase 2** (see
  `plugin_architecture.md`). Still flagged: at 691/672 LOC (file/class), this remains the
  least-understood router relative to its size — Phase 2's fix only added its missing package
  export and did not deep-read its internals, since that was out of Phase 2's approved scope
  (stabilization/bug-fixing, not new investigation). Still a strong candidate for a dedicated
  deep-dive in a future phase.
- **Potential Improvements:** Export fix addressed. Deep-dive still recommended.

### router_r1 (`RouterR1`, no trainer)

- **Purpose:** Multi-round routing and aggregation via reinforcement learning, using a pre-trained
  model rather than something trained inside this repo.
- **Algorithm:** Router-R1 (README cites arXiv:2506.09033, NeurIPS 2025; links a separate
  `ulab-uiuc/Router-R1` repository as the actual training code — this repo only integrates the
  pre-trained result).
- **Training Flow:** None — `llmrouter list-routers` confirms "is a pre-trained model and does not
  support training via this CLI."
- **Inference Flow:** Special-cased in `infer_query` (`ROUTERS_REQUIRING_SPECIAL_ARGS`,
  `router_inference.py:112-115,332-356`) — requires `api_key`/`api_base` from
  `hparam` rather than the standard `API_KEYS` env var flow every other router uses.
- **Inputs:** `hparam.api_base`, `hparam.api_key` (model-serving endpoint for the pre-trained
  Router-R1 model itself, distinct from the candidate LLMs' endpoints).
- **Outputs:** A generated response (per the special-cased handling, `result = 
  router_instance.route_single(...)` is returned directly as `"response"`, not just a model name).
- **Configuration:** `configs/model_config_test/router_r1.yaml`.
- **Dependencies:** README states "tested with vllm==0.6.3 (torch==2.4.0)" — the `router-r1`/`all`
  optional extras — **requires a GPU**; not installed or exercised in this CPU-only environment in
  either phase.
- **Complexity:** Not assessed.
- **Advantages:** **[inference]** Reinforcement-learned multi-round routing should, per the paper's
  premise, handle sequential/compositional queries better than single-shot classifiers — not
  verified against this repo's specific integration.
- **Limitations:** **Not attempted — GPU requirement is a hard environmental blocker** in this
  Phase 0/1 CPU-only setup, not a code defect.
- **Potential Improvements:** N/A within this phase's scope.

### thresholdrouter (`ThresholdRouter` / `ThresholdRouterTrainer`, plugin example)

- **Purpose:** A second, more advanced plugin example (beyond `randomrouter`) demonstrating a
  trainable custom router — per the README, "Advanced trainable router with difficulty
  estimation."
- **Algorithm:** **[inference, not deep-read]** Likely estimates query difficulty and routes to the
  cheapest model that clears a difficulty threshold, based on the README's one-line description and
  the "Cost-optimized routing" pattern shown in the README's own custom-router examples section —
  not confirmed by reading `custom_routers/thresholdrouter/router.py` in full this session.
- **Training Flow / Inference Flow:** **Not attempted in Phase 0 or 1.**
- **Inputs / Outputs:** Not confirmed.
- **Configuration:** No `config.yaml` checked into `custom_routers/thresholdrouter/` — confirmed
  via `docs/metrics/repository_metrics.md`'s Configurations count (only 1 `custom_routers/*/
  config.yaml` found, for `randomrouter`). The README's own usage example for `thresholdrouter`
  passes `--config custom_routers/thresholdrouter/config.yaml`, which does not exist in this
  checkout — **a real, verifiable documentation/repo mismatch**, not an inference.
- **Dependencies:** Not confirmed.
- **Complexity:** Not assessed.
- **Advantages:** Not assessed.
- **Limitations:** Cannot currently be run exactly as the README documents, since its example
  config file is missing from the repo (verified via `find`, not just "not observed").
- **Potential Improvements:** Add the missing `config.yaml`, or update the README's example if the
  intended usage has changed.
