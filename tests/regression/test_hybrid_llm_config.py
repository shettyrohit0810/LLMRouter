import os


CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "configs",
    "model_config_train",
    "hybrid_llm.yaml",
)


def test_hybrid_llm_constructs_with_default_config():
    """Regression test for the Phase 1-verified config/data mismatch bug."""
    from llmrouter.models.hybrid_llm.router import HybridLLMRouter

    router = HybridLLMRouter(CONFIG)
    assert router is not None
