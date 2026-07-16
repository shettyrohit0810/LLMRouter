"""
Integration test for graphrouter (GNN-based routing). Confirmed working end
to end in Phase 0/1 (100-epoch training on CPU, ~32s per
performance_baseline.md) -- this is the slowest of the "always worked"
routers' integration tests but still well within CI-suitable bounds.
"""

import pytest


@pytest.mark.integration
def test_graphrouter_train_and_infer(train_config, test_config):
    from llmrouter.models.graphrouter.router import GraphRouter
    from llmrouter.models.graphrouter.trainer import GraphTrainer

    router = GraphRouter(train_config("graphrouter"))
    trainer = GraphTrainer(router=router, device="cpu")
    trainer.train()

    infer_router = GraphRouter(test_config("graphrouter"))
    result = infer_router.route_single({"query": "What is machine learning?"})
    assert result.get("model_name") or result.get("predicted_llm")
