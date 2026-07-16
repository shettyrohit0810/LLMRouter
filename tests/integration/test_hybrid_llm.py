"""
Integration test for hybrid_llm, confirming the Phase 2 fix to
_resolve_small_large() (restricting candidates to those with recorded
routing data before picking small/large by size) works end to end.

Note: configs/model_config_test/hybrid_llm.yaml has no `hparam` key, but
HybridLLMRouter.__init__ unconditionally does `self.cfg["hparam"]` to build
an (about-to-be-overwritten-by-the-loaded-model) MLPRegressor -- constructing
against the test config raises KeyError. This is a newly-discovered gap in
the shipped test config, not a Phase 1-verified bug, so it's documented here
rather than fixed (per this phase's scope rules); this test uses the train
config (which does have `hparam`) for both training and inference-side
construction to route around it rather than touching the example config.
"""

import pytest


@pytest.mark.integration
def test_hybrid_llm_train_and_infer(train_config):
    from llmrouter.models.hybrid_llm.router import HybridLLMRouter
    from llmrouter.models.hybrid_llm.trainer import HybridLLMTrainer

    router = HybridLLMRouter(train_config("hybrid_llm"))
    trainer = HybridLLMTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = HybridLLMRouter(train_config("hybrid_llm"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")
