"""Backend application configuration."""

import os
from dataclasses import dataclass


@dataclass
class BackendConfig:
    host: str = "0.0.0.0"
    port: int = 8080
    log_level: str = "info"
    # Path to the openclaw_router config this backend mounts and reuses.
    openclaw_config_path: str = "configs/openclaw_example.yaml"
    # Repo root, for resolving relative paths the same way llmrouter.utils.paths does.
    repo_root: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # PostgreSQL connection string (SQLAlchemy URL). Defaults to the local dev
    # container started for Phase 4 (see docs/backend/database.md).
    database_url: str = (
        "postgresql+psycopg2://llmrouter:llmrouter_dev_password@localhost:5434/llmrouter"
    )

    @classmethod
    def from_env(cls) -> "BackendConfig":
        return cls(
            host=os.environ.get("BACKEND_HOST", "0.0.0.0"),
            port=int(os.environ.get("BACKEND_PORT", "8080")),
            log_level=os.environ.get("BACKEND_LOG_LEVEL", "info"),
            openclaw_config_path=os.environ.get(
                "BACKEND_OPENCLAW_CONFIG", "configs/openclaw_example.yaml"
            ),
            database_url=os.environ.get(
                "DATABASE_URL",
                "postgresql+psycopg2://llmrouter:llmrouter_dev_password@localhost:5434/llmrouter",
            ),
        )
