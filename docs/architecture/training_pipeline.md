# Training Pipeline

See `high_level.md` for the verification-marker legend.

## Why Training Is Router-Specific

**[inference]** There is no generic `Trainer.train()` implementation shared across routers beyond
the `BaseTrainer` abstract contract (`train()`, `loss_func()`). This is a reasonable design given
how different the 16 trainable routers' underlying models actually are — confirmed by reading
implementations across this phase's research: `knnrouter` fits an `sklearn` classifier with no
concept of epochs; `mlprouter`/`mfrouter`/`graphrouter`/`gmtrouter` run PyTorch epoch loops of
varying architectures (plain MLP, bilinear factorization, GNN, heterogeneous GNN); `elorouter`
iterates pairwise comparisons with no gradient descent at all. A single shared training loop
couldn't meaningfully serve all of these — the shared contract had to stay at the interface level
(`train()` exists, does *something*, updates `self.router`'s state) rather than the implementation
level.

## Shared Contract

From `llmrouter/models/base_trainer.py` (read in full, `class_relationships.md` has the complete
listing):

- `__init__(self, router, optimizer=None, device="cuda", **kwargs)` — stores `self.router`,
  `self.optimizer`, `self.device`. **Note the default device is `"cuda"`**, not `"cpu"` — every CLI
  invocation in this repo explicitly passes `device=` (via `--device`, defaulting to
  `get_device(None)`'s auto-detection logic in `router_train.py`), so this default is only reached
  if a trainer is constructed directly in Python without specifying a device.
- `train(self, dataloader=None)` — `@abstractmethod`, subclasses must override.
- `loss_func(self, outputs, batch)` — documented as required but not `@abstractmethod` (a plain
  method with `raise NotImplementedError` body) — see `class_relationships.md`'s "Limitations" for
  why this matters (a subclass that never calls it won't be caught until something actually
  invokes it).

## Sequence Diagram: Training

```mermaid
sequenceDiagram
    participant Shell as User (shell)
    participant Main as router_main.py: train_command
    participant Train as router_train.py: train_router
    participant Router as XRouter (MetaRouter subclass)
    participant DataLoader as llmrouter.data.DataLoader
    participant Trainer as XTrainer (BaseTrainer subclass)
    participant Disk as Filesystem

    Shell->>Main: llmrouter train --router knnrouter --config ... --device cpu
    Main->>Train: get_device("cpu") -> "cpu"
    Main->>Train: train_router(router_name, config_path, device, verbose)
    Train->>Train: lookup ROUTER_TRAINER_REGISTRY["knnrouter"] -> (KNNRouter, KNNRouterTrainer)
    Train->>Router: KNNRouter(yaml_path)
    Router->>Router: MetaRouter.__init__: yaml.safe_load(yaml_path)
    Router->>DataLoader: DataLoader(project_root).load_data(cfg, self)
    DataLoader->>Disk: read data_path.* files (query_data, routing_data, llm_data, embeddings)
    Disk-->>DataLoader: file contents
    DataLoader-->>Router: attaches self.query_data_train, self.llm_data, etc. (side effect)
    Router-->>Train: router instance ("MetaRouter initialized successfully")
    Train->>Trainer: KNNRouterTrainer(router=router, device="cpu")
    Train->>Trainer: trainer.train()
    Trainer->>Trainer: fit classifier / run epoch loop (router-specific)
    Trainer->>Disk: save_model(model, save_model_path) -- see configuration_system.md for path resolution
    Disk-->>Trainer: pickle/state written
    Trainer-->>Train: training complete
    Train-->>Main: success
    Main-->>Shell: "Training completed for knnrouter!"
```

Every message in this diagram is confirmed against `llmrouter/cli/router_main.py`'s
`train_command` (lines 24-46), `MetaRouter.__init__` (`meta_router.py:26-63`), and the printed
output actually observed running `llmrouter train --router knnrouter ...` in both Phase 0 and this
phase's Milestone 0 baseline — the print statements quoted ("MetaRouter initialized successfully",
"Training completed for knnrouter!") are exact matches, not paraphrases.

## Model Persistence

Every trainer's `train()` ends by saving its fitted model — via `pickle` (classical-ML routers),
`torch.save`/state dict (PyTorch-based routers), or a router-specific format (e.g. Elo scores as a
plain dict). **Where** the saved file lands is not consistent across routers — see
`configuration_system.md` for the full, source-traced explanation (short version: most trainers
independently recompute a "project root" path with an off-by-one directory-depth bug, landing
saves inside `llmrouter/saved_models/` instead of a repo-root `saved_models/`, while `DCRouter`
computes it correctly).

## Design Tradeoffs

- Router-specific training loops (vs. a shared generic loop) trade code reuse for algorithmic
  correctness — forcing e.g. `graphrouter`'s GNN training and `elorouter`'s pairwise-update loop
  into one shared implementation would likely produce a worse abstraction than what exists now.
- `BaseTrainer.__init__`'s `device="cuda"` default (rather than auto-detecting or defaulting to
  `"cpu"`) means any direct instantiation outside the CLI's explicit `--device` handling silently
  assumes a GPU is present.

## Limitations

- No shared validation/early-stopping mechanism across trainers — `mlprouter`'s 100-epoch run
  (Phase 0) printed only training accuracy, no validation metric; `graphrouter`'s run did print a
  validation result per epoch but showed its best result at epoch 0 with no automatic stopping
  (see `router_pipeline.md`'s graphrouter entry).
- Training failures are not uniformly caught — `train_command`'s `try/except` (lines 33-46)
  catches everything at the CLI boundary and exits with code 1, which is why `dcrouter`'s and
  `gmtrouter`'s Phase 0 failures produced a clean traceback-and-exit rather than a silent hang or
  corrupted partial save.

## Future Refactoring Opportunities

- Unify the per-trainer "project root" computation (see `configuration_system.md`) into one shared
  helper in `llmrouter/utils/`, eliminating the copy-pasted, inconsistently-buggy version currently
  duplicated across at least 6 trainer files.
- Consider a shared, opt-in validation/early-stopping utility for the PyTorch-based trainers
  (`mlprouter`, `mfrouter`, `graphrouter`, `gmtrouter`) given the epoch-0-best behavior observed in
  `graphrouter`.
