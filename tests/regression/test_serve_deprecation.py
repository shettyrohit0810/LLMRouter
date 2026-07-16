from unittest.mock import patch

import pytest


def test_openclaw_router_still_loads_builtin_routers():
    """Confirm the canonical implementation continues to work correctly."""
    from openclaw_router.routers import LLMRouterAdapter

    adapter = LLMRouterAdapter("knnrouter")
    assert adapter.router is not None
    assert type(adapter.router).__name__ == "KNNRouter"


def test_llmrouter_serve_create_app_emits_deprecation_warning():
    """Deprecated code must emit a warning rather than silently failing."""
    from llmrouter.serve import create_app

    with pytest.warns(DeprecationWarning, match="deprecated"):
        try:
            create_app(config_path="configs/openclaw_example.yaml")
        except Exception:
            # May fail for unrelated config/server reasons -- only the
            # warning itself is under test here.
            pass


def test_llmrouter_serve_run_server_emits_deprecation_warning():
    """
    run_server() ultimately calls uvicorn.run(), which blocks forever serving
    real HTTP traffic -- never invoke it for real in a test. Mock it out so
    only the deprecation-warning behavior (not actual serving) is under test.
    """
    from llmrouter.serve import run_server

    with patch("llmrouter.serve.server.uvicorn.run") as mock_uvicorn_run:
        with pytest.warns(DeprecationWarning, match="deprecated"):
            try:
                run_server(app=object())  # non-None app skips create_app()
            except Exception:
                pass
        mock_uvicorn_run.assert_called_once()
