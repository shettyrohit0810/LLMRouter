def test_knnmultiroundrouter_importable_from_package():
    from llmrouter.models import KNNMultiRoundRouter

    assert KNNMultiRoundRouter is not None


def test_llmmultiroundrouter_importable_from_package():
    from llmrouter.models import LLMMultiRoundRouter

    assert LLMMultiRoundRouter is not None


def test_cli_still_works_for_both_routers():
    from llmrouter.cli.router_inference import ROUTER_REGISTRY

    assert "knnmultiroundrouter" in ROUTER_REGISTRY
    assert "llmmultiroundrouter" in ROUTER_REGISTRY
