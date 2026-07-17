# Multi-stage build: heavy compile toolchain (torch-geometric, sentencepiece,
# protobuf) stays in the builder stage only, keeping the runtime image lean.

FROM python:3.10-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Only the files pip needs to resolve/install dependencies -- the base
# runtime install, no dev tooling (ruff/mypy/pytest) and no application
# source yet, so dependency layers cache independently of source changes.
COPY pyproject.toml README.md LICENSE ./
COPY llmrouter/__init__.py llmrouter/__init__.py
COPY openclaw_router/__init__.py openclaw_router/__init__.py

RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.10-slim

WORKDIR /app

COPY --from=builder /install /usr/local

# Application source. custom_routers/, custom_tasks/, backend/, and scripts/
# are not packaged by pyproject.toml's [tool.setuptools.packages.find]
# (llmrouter*/openclaw_router* only) -- PYTHONPATH=/app below makes them
# importable the same way the editable dev install does.
COPY llmrouter/ llmrouter/
COPY openclaw_router/ openclaw_router/
COPY custom_routers/ custom_routers/
COPY custom_tasks/ custom_tasks/
COPY backend/ backend/
COPY scripts/ scripts/
COPY configs/ configs/
COPY data/ data/
COPY alembic.ini alembic.ini

ENV PYTHONPATH=/app
ENV BACKEND_HOST=0.0.0.0
ENV BACKEND_PORT=8080

EXPOSE 8080

CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8080"]
