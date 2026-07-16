import os


CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "configs",
    "model_config_train",
    "gmtrouter.yaml",
)


def test_gmtrouter_constructs_without_error():
    """Regression test for the Phase 1-verified missing model= bug."""
    from llmrouter.models.gmtrouter.router import GMTRouter

    router = GMTRouter(CONFIG)
    assert router is not None
    assert hasattr(router, "route_single")
