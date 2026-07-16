"""Unified backend ASGI application.

Hosts two API surfaces under one deployable:
- /api/v1/*  -- new management API (this package)
- /v1/*      -- existing OpenAI-compatible API, unchanged, from openclaw_router

openclaw_router is mounted as a sub-application, not reimplemented -- zero lines
of openclaw_router/*.py change because of this backend's existence.
"""
from fastapi import APIRouter, FastAPI

from backend.config import BackendConfig
from backend.api.exceptions.handlers import register_exception_handlers
from backend.api.health.routes import router as health_router
from backend.api.middleware.logging_context import configure_logging
from backend.api.routers.management import router as management_router


def create_app(config: BackendConfig | None = None) -> FastAPI:
    config = config or BackendConfig.from_env()
    configure_logging(config.log_level)

    app = FastAPI(
        title="LLMRouter Backend",
        description="Production backend: management API + mounted OpenAI-compatible API",
        version="0.1.0",
    )
    register_exception_handlers(app)

    # Register this backend's own routes FIRST -- Starlette checks routes in the
    # order they were added, so /health here wins over openclaw_router's own
    # /health once mounted below at the same exact path.
    app.include_router(health_router)

    # Versioned management API.
    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(management_router)
    app.include_router(api_v1)

    # Mount the existing, unmodified OpenClaw Router app at root. Its own routes
    # (/v1/models, /v1/chat/completions, /v1/chat/ws, its own /health) remain
    # reachable at their existing paths -- nothing about openclaw_router changes.
    from openclaw_router import create_app as create_openclaw_app

    openclaw_app = create_openclaw_app(config_path=config.openclaw_config_path)
    app.mount("", openclaw_app)

    return app


app = create_app()
