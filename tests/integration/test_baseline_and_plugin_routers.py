"""
Integration tests for routers that need no training: the two baseline
routers (smallest/largest by size) and the randomrouter plugin example.
"""

import pytest


@pytest.mark.integration
def test_smallest_llm_infers(test_config):
    from llmrouter.models.smallest_llm.router import SmallestLLM

    router = SmallestLLM(test_config("smallest_llm"))
    result = router.route_single({"query": "Hi"})
    assert result.get("model_name") or result.get("predicted_llm")


@pytest.mark.integration
def test_largest_llm_infers(test_config):
    from llmrouter.models.largest_llm.router import LargestLLM

    router = LargestLLM(test_config("largest_llm"))
    result = router.route_single({"query": "Hi"})
    assert result.get("model_name") or result.get("predicted_llm")


@pytest.mark.integration
def test_randomrouter_infers(repo_root):
    import os

    from custom_routers.randomrouter.router import RandomRouter

    config_path = os.path.join(repo_root, "custom_routers", "randomrouter", "config.yaml")
    router = RandomRouter(config_path)
    result = router.route_single({"query": "Hello world"})
    assert result.get("model_name") or result.get("predicted_llm")
