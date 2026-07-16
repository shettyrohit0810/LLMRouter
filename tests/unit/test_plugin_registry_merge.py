"""
Characterization tests for the plugin-registry merge logic in
router_inference.py (ROUTER_REGISTRY) and router_train.py
(ROUTER_TRAINER_REGISTRY / UNSUPPORTED_ROUTERS).

Phase 2 Milestone 3 originally planned to replace each module's inline
merge loop with a call to PluginRegistry.register_to_dict(). Investigation
found that method's semantics do not actually match either consumer:

- register_to_dict() puts a bare router class in the target dict when a
  plugin has no trainer, and a (router_class, trainer_class) tuple when it
  does.
- router_inference.py's ROUTER_REGISTRY always wants a bare router class,
  trainer or not (its inline loop explicitly unwraps the tuple via
  `router_class[0]` regardless of whether a trainer exists).
- router_train.py's ROUTER_TRAINER_REGISTRY wants a (router_class,
  trainer_class) tuple only when a trainer exists; when it doesn't, the
  router is marked UNSUPPORTED_ROUTERS with a reason string, not added to
  ROUTER_TRAINER_REGISTRY as a bare class at all.

Neither call site's behavior matches register_to_dict()'s. Using it at
either site would be a real behavior change (a regression), not a
behavior-preserving refactor -- so Milestone 3 does not apply the originally
planned replacement (see docs/architecture/plugin_architecture.md's
correction and phase2_completion_report.md). These tests lock down the
current, correct, per-consumer behavior instead.
"""


def test_router_registry_always_holds_bare_router_classes():
    from llmrouter.cli.router_inference import ROUTER_REGISTRY

    assert "randomrouter" in ROUTER_REGISTRY
    assert "thresholdrouter" in ROUTER_REGISTRY
    # Both plugin routers with (ThresholdRouter has a trainer) and without
    # (RandomRouter also has one, per custom_routers/randomrouter/trainer.py)
    # a trainer must appear as bare classes here, never as tuples.
    assert not isinstance(ROUTER_REGISTRY["randomrouter"], tuple)
    assert not isinstance(ROUTER_REGISTRY["thresholdrouter"], tuple)


def test_router_trainer_registry_holds_tuples_for_trainable_plugins():
    from llmrouter.cli.router_train import ROUTER_TRAINER_REGISTRY

    assert "randomrouter" in ROUTER_TRAINER_REGISTRY
    assert "thresholdrouter" in ROUTER_TRAINER_REGISTRY
    router_class, trainer_class = ROUTER_TRAINER_REGISTRY["randomrouter"]
    assert trainer_class is not None
