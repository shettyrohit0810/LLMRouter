# Class Relationships

See `high_level.md` for the verification-marker legend.

## The Shared Contract

Every router and (nearly) every trainer in LLMRouter extends one of two abstract base classes,
both read in full this session:

- **`MetaRouter(nn.Module, ABC)`** [source: `llmrouter/models/meta_router.py:11`] — requires
  subclasses to implement `route_batch(self, batch)` and `route_single(self, batch)`
  (`@abstractmethod`, lines 69-99). Its `__init__(self, model: nn.Module, yaml_path: str | None =
  None, resources=None)` (line 26) does real work when `yaml_path` is given: it loads the YAML,
  constructs a `DataLoader` and calls `load_data(self.cfg, self)` to attach dataset fields directly
  onto the router instance as a side effect (`self.query_data_train`, `self.llm_data`, etc. — see
  `configuration_system.md`), and extracts `metric.weights` into `self.metric_weights`. **`model`
  has no default value — it is a required positional argument.**
- **`BaseTrainer(ABC)`** [source: `llmrouter/models/base_trainer.py:6`] — requires subclasses to
  implement `train(self, dataloader=None)` (`@abstractmethod`, line 54). `loss_func` is documented
  as "subclasses must implement" but is a plain method with a `raise NotImplementedError` body,
  not `@abstractmethod` — a subclass that never calls `loss_func` won't be caught at
  instantiation time the way a missing `train()` would be.

## Class Diagram

```mermaid
classDiagram
    class MetaRouter {
        <<abstract>>
        +nn.Module model
        +dict cfg
        +route_batch(batch)*
        +route_single(batch)*
        +forward(batch)
        +save_router(path)
        +load_router(path)
    }
    class BaseTrainer {
        <<abstract>>
        +router
        +device
        +train(dataloader)*
        +loss_func(outputs, batch)
    }

    MetaRouter <|-- KNNRouter
    MetaRouter <|-- SVMRouter
    MetaRouter <|-- MLPRouter
    MetaRouter <|-- MFRouter
    MetaRouter <|-- EloRouter
    MetaRouter <|-- DCRouter
    MetaRouter <|-- AutomixRouter
    MetaRouter <|-- HybridLLMRouter
    MetaRouter <|-- GraphRouter
    MetaRouter <|-- CausalLMRouter
    MetaRouter <|-- GMTRouter
    MetaRouter <|-- PersonalizedRouter
    MetaRouter <|-- TSRouter
    MetaRouter <|-- KNNMultiRoundRouter
    MetaRouter <|-- LLMMultiRoundRouter
    MetaRouter <|-- RouterR1
    MetaRouter <|-- SmallestLLM
    MetaRouter <|-- LargestLLM
    MetaRouter <|-- RandomRouter
    MetaRouter <|-- ThresholdRouter

    BaseTrainer <|-- KNNRouterTrainer
    BaseTrainer <|-- SVMRouterTrainer
    BaseTrainer <|-- MLPTrainer
    BaseTrainer <|-- MFRouterTrainer
    BaseTrainer <|-- EloRouterTrainer
    BaseTrainer <|-- DCTrainer
    BaseTrainer <|-- AutomixRouterTrainer
    BaseTrainer <|-- HybridLLMTrainer
    BaseTrainer <|-- GraphTrainer
    BaseTrainer <|-- CausalLMTrainer
    BaseTrainer <|-- GMTRouterTrainer
    BaseTrainer <|-- PersonalizedRouterTrainer
    BaseTrainer <|-- TSRouterTrainer
    BaseTrainer <|-- KNNMultiRoundRouterTrainer
    BaseTrainer <|-- RandomRouterTrainer
    BaseTrainer <|-- ThresholdRouterTrainer
```

Every edge above is `grep`-confirmed (`grep -rn "^class .*MetaRouter" llmrouter/models/*/router.py
custom_routers/*/router.py` and the equivalent for `BaseTrainer`/`trainer.py`, run this session) —
20/20 routers extend `MetaRouter`, 16/20 have a trainer extending `BaseTrainer`. The 4 without a
trainer are `LargestLLM`/`SmallestLLM` (baseline routers, no training needed — confirmed by the
CLI's "not available for training" list) and `RouterR1`/`LLMMultiRoundRouter` (pretrained /
LLM-reasoning-based, no trainer implementation — same CLI list, cross-checked against Phase 0's
`llmrouter list-routers` output).

## What Happened When a Subclass Violated the Contract: `GMTRouter` (Fixed in Phase 2)

This was a concrete, fully source-traced example of contract violation, not a hypothetical, and is
preserved here as a worked example even though it's now fixed. Every correctly-implemented router's
`__init__` passes `model=` to `super().__init__()` — e.g. `RandomRouter` does
`super().__init__(model=model, yaml_path=yaml_path)` (the README's own documented pattern, matching
`custom_routers/randomrouter/router.py`). `GMTRouter` did not:

```python
# llmrouter/models/gmtrouter/router.py:54-61 (pre-Phase-2)
def __init__(self, yaml_path: str):
    ...
    super().__init__(yaml_path=yaml_path)   # missing model= — MetaRouter.__init__ requires it
```

Because `MetaRouter.__init__`'s `model` parameter has no default, this raised
`TypeError: MetaRouter.__init__() missing 1 required positional argument: 'model'` the instant
`GMTRouter(yaml_path)` was called — **not** a subtler runtime failure. This was independently
observed as a training-time crash in Phase 0 and traced to its exact source line in Phase 1.
**Fixed in Phase 2** by passing a placeholder `nn.Identity()` as `model=` (the real
`GMTRouterModel` is built later, once graph data is available — the same lazy-model pattern
`TSRouter` already uses elsewhere in this codebase). See `router_pipeline.md`'s `gmtrouter` entry
for the full write-up, including a separate, still-unfixed data-availability issue the fix
surfaced.

## Design Tradeoffs

- Using `ABC` + `@abstractmethod` for `route_batch`/`route_single`/`train` means Python itself
  refuses to instantiate a subclass missing those specific methods — but `MetaRouter.__init__`'s
  `model` requirement is enforced only by a plain `TypeError` at call time, not by any
  `ABC`-provided mechanism, since it's a constructor argument, not an abstract method. This is why
  `GMTRouter` gets past class definition and dies only at instantiation — Python's ABC machinery
  can't catch "forgot to pass an argument to super()."
- `nn.Module` as `MetaRouter`'s other base class means every router — even ones with no learnable
  parameters at all, like `EloRouter` or the baseline `SmallestLLM`/`LargestLLM` — carries the full
  PyTorch module machinery (state dict, `.to(device)`, hooks). **[inference]** This is presumably
  for uniformity (every router can be saved/loaded via `save_router`/`load_router`'s
  `torch.save`/`state_dict()` calls) rather than because every router actually needs gradient-based
  training.

## Limitations

- `loss_func`'s "must implement" contract isn't enforced by `ABC` (see above) — a new trainer
  subclass that forgets to override it will only fail if and when something actually calls it, not
  at definition or instantiation time.

## Future Refactoring Opportunities

- Making `MetaRouter.__init__`'s `model` parameter validation happen via an `@abstractmethod`
  hook subclasses must satisfy (rather than a plain constructor arg) would surface the `GMTRouter`
  class of bug at import/definition time via static analysis, rather than only at first
  instantiation.
