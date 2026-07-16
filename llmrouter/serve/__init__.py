"""
LLMRouter Serve Module
======================
Provides an OpenAI-compatible API service that integrates directly with OpenClaw and other frontends.

.. deprecated:: Phase 2
    This module is deprecated in favor of ``openclaw_router`` (the implementation
    the ``llmrouter serve`` CLI command actually uses). Its ``RouterAdapter`` only
    loads routers from ``custom_routers/*`` and silently falls back to random
    selection for any of the 18 built-in routers -- see
    ``docs/architecture/decisions/0001-openclaw-server-deprecation.md`` for the
    full analysis and removal plan. ``create_app``/``run_server`` below emit a
    ``DeprecationWarning`` on use; the module is not deleted or functionally
    changed in Phase 2.

Usage:
    llmrouter serve --router randomrouter --config config.yaml --port 8000

Or in code (deprecated -- use openclaw_router instead):
    from llmrouter.serve import create_app, run_server
    app = create_app(router_name="randomrouter", config_path="config.yaml")
    run_server(app, port=8000)
"""

import warnings

from .config import ServeConfig

_DEPRECATION_MESSAGE = (
    "llmrouter.serve is deprecated and known to incorrectly load built-in "
    "routers (its RouterAdapter only loads from custom_routers/*, silently "
    "falling back to random selection otherwise). Use openclaw_router (the "
    "'llmrouter serve' CLI command) instead. See "
    "docs/architecture/decisions/0001-openclaw-server-deprecation.md."
)


def create_app(*args, **kwargs):
    warnings.warn(_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=2)
    from .server import create_app as _create_app
    return _create_app(*args, **kwargs)


def run_server(*args, **kwargs):
    warnings.warn(_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=2)
    from .server import run_server as _run_server
    return _run_server(*args, **kwargs)


__all__ = ["create_app", "run_server", "ServeConfig"]
