"""Management API endpoints -- every handler here is a thin wrapper calling
existing llmrouter functions. No routing, training, or evaluation logic is
implemented in this module."""

import logging
import time
import uuid
from typing import Optional

import yaml
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.api.dependencies.project_context import ProjectContext, get_optional_project_context
from backend.api.schemas.benchmark import (
    BenchmarkCompareRequest,
    BenchmarkCompareResult,
    BenchmarkRequest,
    BenchmarkResponse,
)
from backend.api.schemas.inference import InferRequest, InferResponse, RouteRequest, RouteResponse
from backend.api.schemas.jobs import JobListResponse, JobResponse
from backend.api.schemas.routers import ModelListResponse, RouterListResponse
from backend.api.schemas.training import TrainAcceptedResponse, TrainRequest
from backend.api.services import audit, experiments, registry, router_registry, usage
from backend.api.services.jobs import get_job_manager
from backend.db.models.jobs import TrainingJobDetail
from backend.db.session import get_db, session_scope

logger = logging.getLogger("backend.management")

router = APIRouter(tags=["management"])


def _record_usage_safe(
    db: Session,
    project_context: Optional[ProjectContext],
    *,
    endpoint: str,
    router_name: Optional[str] = None,
    model_name: Optional[str] = None,
    latency_ms: float,
    tokens_input: Optional[int] = None,
    tokens_output: Optional[int] = None,
    status_code: int = 200,
) -> None:
    """Usage tracking is auxiliary bookkeeping, same as experiment/registry
    creation -- a failure here must never affect the actual request/job
    outcome. Only records when a project context resolved (API-key call
    whose key has a project); see backend/api/services/usage.py."""
    if project_context is None:
        return
    try:
        usage.record_usage(
            db,
            organization_id=project_context.organization_id,
            project_id=project_context.project_id,
            api_key_id=project_context.api_key_id,
            user_id=project_context.user_id,
            endpoint=endpoint,
            router_name=router_name,
            model_name=model_name,
            latency_ms=latency_ms,
            tokens_input=tokens_input,
            tokens_output=tokens_output,
            status_code=status_code,
        )
    except Exception:
        db.rollback()
        logger.exception("Failed to record usage for %s", endpoint)


def _read_save_model_path(config_path: str) -> Optional[str]:
    """Every router's training config declares model_path.save_model_path
    (verified across configs/model_config_train/*.yaml) -- read it from the
    same config file already passed to train_router(), rather than
    hardcoding a per-router checkpoint-path convention that would need to
    special-case routers whose save path doesn't match the common
    saved_models/<name>/<name>.<ext> pattern (e.g. causallm_router, which
    saves to a bare directory)."""
    try:
        with open(config_path) as f:
            config = yaml.safe_load(f)
        return config.get("model_path", {}).get("save_model_path")
    except (OSError, yaml.YAMLError):
        return None


@router.get("/routers", response_model=RouterListResponse)
async def get_routers():
    return RouterListResponse(routers=router_registry.list_routers())


@router.get("/models", response_model=ModelListResponse)
async def get_models(
    llm_data_path: str = Query(
        "data/example_data/llm_candidates/default_llm.json",
        description="Path to the LLM candidates JSON file",
    ),
):
    return ModelListResponse(models=router_registry.list_models(llm_data_path))


@router.post("/route", response_model=RouteResponse)
def route(
    request: RouteRequest,
    project_context: Optional[ProjectContext] = Depends(get_optional_project_context),
    db: Session = Depends(get_db),
):
    from llmrouter.cli.router_inference import load_router, route_query

    start = time.time()
    router_instance = load_router(request.router, request.config_path)
    result = route_query(request.query, router_instance, request.router)
    duration = time.time() - start

    _record_usage_safe(
        db,
        project_context,
        endpoint="/api/v1/route",
        router_name=request.router,
        model_name=result.get("model_name"),
        latency_ms=duration * 1000,
    )

    return RouteResponse(**{k: v for k, v in result.items() if k in RouteResponse.model_fields})


@router.post("/infer", response_model=InferResponse)
def infer(
    request: InferRequest,
    project_context: Optional[ProjectContext] = Depends(get_optional_project_context),
    db: Session = Depends(get_db),
):
    from llmrouter.cli.router_inference import infer_query, load_router

    start = time.time()
    router_instance = load_router(request.router, request.config_path)
    result = infer_query(
        request.query,
        router_instance,
        request.router,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
    )
    duration = time.time() - start

    experiment_id = None
    if request.create_experiment and project_context is not None:
        # Experiment tracking is auxiliary bookkeeping -- a failure here must
        # never turn a successful inference call into an error response.
        try:
            experiment = experiments.create_experiment(
                db,
                project_id=project_context.project_id,
                job_id=None,
                experiment_type="infer",
                router_name=request.router,
                metrics={"success": result.get("success", False)},
                metadata={"temperature": request.temperature, "max_tokens": request.max_tokens},
                duration_seconds=duration,
                created_by=project_context.user_id,
            )
            experiment_id = experiment.id
        except Exception:
            # Roll back the failed flush -- `db` is the same request-scoped
            # session `_record_usage_safe()` below (and get_db()'s own
            # commit-on-teardown) still need to use; an unrolled-back
            # PendingRollbackError here would otherwise surface as a 500 at
            # response-commit time despite the request itself succeeding.
            db.rollback()
            logger.exception("Failed to create experiment record for infer call")

    _record_usage_safe(
        db,
        project_context,
        endpoint="/api/v1/infer",
        router_name=request.router,
        model_name=result.get("model_name"),
        latency_ms=duration * 1000,
        # No token metering wired into infer_query()'s underlying LLM call
        # path yet -- honest None rather than a fabricated estimate.
        tokens_input=None,
        tokens_output=None,
        # infer_query() itself never raises on a failed LLM call -- a
        # failure surfaces as result["success"]=False with HTTP 200 (an
        # expected, handled outcome per Phase 3's design), so the HTTP
        # status really is always 200 here.
        status_code=200,
    )

    return InferResponse(
        **{k: v for k, v in result.items() if k in InferResponse.model_fields},
        experiment_id=experiment_id,
    )


@router.post("/train", response_model=TrainAcceptedResponse, status_code=202)
async def train(
    request: TrainRequest,
    background_tasks: BackgroundTasks,
    project_context: Optional[ProjectContext] = Depends(get_optional_project_context),
    db: Session = Depends(get_db),
):
    from llmrouter.cli.router_train import train_router

    def _run():
        start = time.time()
        train_router(
            router_name=request.router,
            config_path=request.config_path,
            device=request.device,
            verbose=False,
        )
        duration = time.time() - start

        # Both blocks below are auxiliary bookkeeping -- a failure in either
        # must never turn a successful training run into a FAILED job. Each
        # gets its own try/except rather than one wrapping both, so a
        # registry failure doesn't also suppress a (successful) experiment
        # record or vice versa.
        router_version_id = None
        checkpoint_path = _read_save_model_path(request.config_path)
        if checkpoint_path is not None:
            try:
                with session_scope() as db:
                    version = registry.register_router_version(
                        db,
                        router_name=request.router,
                        version_label=f"train-{uuid.uuid4().hex[:8]}",
                        checkpoint_path=checkpoint_path,
                        training_job_id=uuid.UUID(job.job_id),
                        project_id=project_context.project_id if project_context else None,
                        metadata={"config_path": request.config_path, "device": request.device},
                    )
                    router_version_id = version.id
                    db.add(
                        TrainingJobDetail(
                            job_id=uuid.UUID(job.job_id),
                            router_name=request.router,
                            config_path=request.config_path,
                            device=request.device,
                            router_version_id=router_version_id,
                        )
                    )
            except Exception:
                logger.exception("Failed to register router version/training job detail")

        if request.create_experiment and project_context is not None:
            try:
                with session_scope() as db:
                    experiments.create_experiment(
                        db,
                        project_id=project_context.project_id,
                        job_id=uuid.UUID(job.job_id),
                        experiment_type="train",
                        router_name=request.router,
                        router_version=str(router_version_id) if router_version_id else None,
                        metadata={"device": request.device, "config_path": request.config_path},
                        duration_seconds=duration,
                        created_by=project_context.user_id,
                    )
            except Exception:
                logger.exception("Failed to create experiment record for train job")

        with session_scope() as db:
            _record_usage_safe(
                db,
                project_context,
                endpoint="/api/v1/train",
                router_name=request.router,
                latency_ms=duration * 1000,
            )

        return {"router": request.router, "config_path": request.config_path}

    manager = get_job_manager()
    job = manager.submit("train", _run)
    background_tasks.add_task(manager.run, job.job_id, _run)
    if project_context is not None:
        audit.record_event(
            db,
            action="job.train_submitted",
            user_id=project_context.user_id,
            organization_id=project_context.organization_id,
            project_id=project_context.project_id,
            api_key_id=project_context.api_key_id,
            resource_type="job",
            resource_id=job.job_id,
            metadata={"router": request.router, "config_path": request.config_path},
        )
    return TrainAcceptedResponse(job_id=job.job_id)


@router.post("/benchmark", response_model=BenchmarkResponse, status_code=202)
async def benchmark(
    request: BenchmarkRequest,
    background_tasks: BackgroundTasks,
    project_context: Optional[ProjectContext] = Depends(get_optional_project_context),
    db: Session = Depends(get_db),
):
    from backend.api.services.benchmark import run_benchmark

    def _run():
        start = time.time()
        result = run_benchmark(
            request.router, request.config_path, request.dataset, request.sample_size
        )
        duration = time.time() - start

        if request.create_experiment and project_context is not None:
            try:
                with session_scope() as db:
                    experiments.create_experiment(
                        db,
                        project_id=project_context.project_id,
                        job_id=uuid.UUID(job.job_id),
                        experiment_type="benchmark",
                        router_name=request.router,
                        metrics={
                            "accuracy": result.accuracy,
                            "average_latency_seconds": result.average_latency_seconds,
                            "average_token_usage": result.average_token_usage,
                            "failures": result.failures,
                        },
                        metadata={"dataset": request.dataset, "sample_size": request.sample_size},
                        duration_seconds=duration,
                        created_by=project_context.user_id,
                    )
            except Exception:
                logger.exception("Failed to create experiment record for benchmark job")

        with session_scope() as db:
            _record_usage_safe(
                db,
                project_context,
                endpoint="/api/v1/benchmark",
                router_name=request.router,
                latency_ms=duration * 1000,
                # average_token_usage is a plain float (never None) on
                # BenchmarkResult -- 0 here is a real value (no queries
                # scored), not "unknown", so round it directly.
                tokens_output=round(result.average_token_usage),
            )

        return result.model_dump()

    manager = get_job_manager()
    job = manager.submit("benchmark", _run)
    background_tasks.add_task(manager.run, job.job_id, _run)
    if project_context is not None:
        audit.record_event(
            db,
            action="job.benchmark_submitted",
            user_id=project_context.user_id,
            organization_id=project_context.organization_id,
            project_id=project_context.project_id,
            api_key_id=project_context.api_key_id,
            resource_type="job",
            resource_id=job.job_id,
            metadata={"router": request.router, "dataset": request.dataset},
        )
    return BenchmarkResponse(job_id=job.job_id)


@router.post("/benchmark/compare", response_model=BenchmarkResponse, status_code=202)
async def benchmark_compare(
    request: BenchmarkCompareRequest,
    background_tasks: BackgroundTasks,
    project_context: Optional[ProjectContext] = Depends(get_optional_project_context),
    db: Session = Depends(get_db),
):
    from backend.api.services.benchmark import run_benchmark_compare

    def _run():
        start = time.time()
        results = run_benchmark_compare(request.config_paths, request.dataset, request.sample_size)
        ranking = [r.router for r in results]
        duration = time.time() - start

        if request.create_experiment and project_context is not None:
            try:
                with session_scope() as db:
                    experiments.create_experiment(
                        db,
                        project_id=project_context.project_id,
                        job_id=uuid.UUID(job.job_id),
                        experiment_type="benchmark_compare",
                        metrics={"ranking": ranking},
                        metadata={"routers": request.routers, "dataset": request.dataset},
                        duration_seconds=duration,
                        created_by=project_context.user_id,
                    )
            except Exception:
                logger.exception("Failed to create experiment record for benchmark_compare job")

        with session_scope() as db:
            _record_usage_safe(
                db,
                project_context,
                endpoint="/api/v1/benchmark/compare",
                latency_ms=duration * 1000,
            )

        return BenchmarkCompareResult(leaderboard=results, ranking=ranking).model_dump()

    manager = get_job_manager()
    job = manager.submit("benchmark_compare", _run)
    background_tasks.add_task(manager.run, job.job_id, _run)
    if project_context is not None:
        audit.record_event(
            db,
            action="job.benchmark_compare_submitted",
            user_id=project_context.user_id,
            organization_id=project_context.organization_id,
            project_id=project_context.project_id,
            api_key_id=project_context.api_key_id,
            resource_type="job",
            resource_id=job.job_id,
            metadata={"routers": request.routers, "dataset": request.dataset},
        )
    return BenchmarkResponse(job_id=job.job_id)


def _job_to_response(db: Session, job) -> JobResponse:
    experiment = experiments.get_experiment_for_job(db, uuid.UUID(job.job_id))
    return JobResponse(**job.to_dict(), experiment_id=experiment.id if experiment else None)


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str, db: Session = Depends(get_db)):
    manager = get_job_manager()
    job = manager.store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return _job_to_response(db, job)


@router.get("/jobs", response_model=JobListResponse)
def list_jobs(limit: int = 50, db: Session = Depends(get_db)):
    manager = get_job_manager()
    return JobListResponse(jobs=[_job_to_response(db, j) for j in manager.store.list(limit)])


@router.get("/metrics")
async def metrics():
    """Repository/runtime metrics -- reuses scripts/repo_metrics.py's existing
    computation rather than reimplementing it."""
    import os
    import sys

    this_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(this_dir)))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from scripts.repo_metrics import build_metrics

    return build_metrics()
