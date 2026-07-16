"""Unified backend ASGI application.

Hosts two API surfaces under one deployable:
- /api/v1/*  -- new management API (this package)
- /v1/*      -- existing OpenAI-compatible API, unchanged, from openclaw_router

openclaw_router is mounted as a sub-application, not reimplemented -- zero lines
of openclaw_router/*.py change because of this backend's existence.
"""
from fastapi import APIRouter, FastAPI

from backend.config import BackendConfig
from backend.api.health.routes import router as health_router


def create_app(config: BackendConfig | None = None) -> FastAPI:
    config = config or BackendConfig.from_env()

    app = FastAPI(
        title="LLMRouter Backend",
        description="Production backend: management API + mounted OpenAI-compatible API",
        version="0.1.0",
    )

    # Register this backend's own routes FIRST -- Starlette checks routes in the
    # order they were added, so /health here wins over openclaw_router's own
    # /health once mounted below at the same exact path.
    app.include_router(health_router)

    # Versioned management API. Empty until Milestone 4 populates it -- included
    # here so the prefix and OpenAPI grouping exist from this milestone onward.
    api_v1 = APIRouter(prefix="/api/v1")
    app.include_router(api_v1)

    # Mount the existing, unmodified OpenClaw Router app at root. Its own routes
    # (/v1/models, /v1/chat/completions, /v1/chat/ws, its own /health) remain
    # reachable at their existing paths -- nothing about openclaw_router changes.
    from openclaw_router import create_app as create_openclaw_app

    openclaw_app = create_openclaw_app(config_path=config.openclaw_config_path)
    app.mount("", openclaw_app)

    return app


app = create_app()
