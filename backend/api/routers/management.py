"""Management API endpoints -- every handler here is a thin wrapper calling
existing llmrouter functions. No routing, training, or evaluation logic is
implemented in this module."""
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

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
from backend.api.services import router_registry
from backend.api.services.jobs import get_job_manager

router = APIRouter(tags=["management"])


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
async def route(request: RouteRequest):
    from llmrouter.cli.router_inference import load_router, route_query

    router_instance = load_router(request.router, request.config_path)
    result = route_query(request.query, router_instance, request.router)
    return RouteResponse(**{k: v for k, v in result.items() if k in RouteResponse.model_fields})


@router.post("/infer", response_model=InferResponse)
async def infer(request: InferRequest):
    from llmrouter.cli.router_inference import infer_query, load_router

    router_instance = load_router(request.router, request.config_path)
    result = infer_query(
        request.query,
        router_instance,
        request.router,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
    )
    return InferResponse(**{k: v for k, v in result.items() if k in InferResponse.model_fields})


@router.post("/train", response_model=TrainAcceptedResponse, status_code=202)
async def train(request: TrainRequest, background_tasks: BackgroundTasks):
    from llmrouter.cli.router_train import train_router

    manager = get_job_manager()
    job = manager.submit("train", lambda: None)

    def _run():
        train_router(
            router_name=request.router,
            config_path=request.config_path,
            device=request.device,
            verbose=False,
        )
        return {"router": request.router, "config_path": request.config_path}

    background_tasks.add_task(manager.run, job.job_id, _run)
    return TrainAcceptedResponse(job_id=job.job_id)


@router.post("/benchmark", response_model=BenchmarkResponse, status_code=202)
async def benchmark(request: BenchmarkRequest, background_tasks: BackgroundTasks):
    from backend.api.services.benchmark import run_benchmark

    manager = get_job_manager()
    job = manager.submit("benchmark", lambda: None)

    def _run():
        return run_benchmark(
            request.router, request.config_path, request.dataset, request.sample_size
        ).model_dump()

    background_tasks.add_task(manager.run, job.job_id, _run)
    return BenchmarkResponse(job_id=job.job_id)


@router.post("/benchmark/compare", response_model=BenchmarkResponse, status_code=202)
async def benchmark_compare(request: BenchmarkCompareRequest, background_tasks: BackgroundTasks):
    from backend.api.services.benchmark import run_benchmark_compare

    manager = get_job_manager()
    job = manager.submit("benchmark_compare", lambda: None)

    def _run():
        results = run_benchmark_compare(
            request.config_paths, request.dataset, request.sample_size
        )
        return BenchmarkCompareResult(
            leaderboard=results, ranking=[r.router for r in results]
        ).model_dump()

    background_tasks.add_task(manager.run, job.job_id, _run)
    return BenchmarkResponse(job_id=job.job_id)


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str):
    manager = get_job_manager()
    job = manager.store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return JobResponse(**job.to_dict())


@router.get("/jobs", response_model=JobListResponse)
async def list_jobs(limit: int = 50):
    manager = get_job_manager()
    return JobListResponse(jobs=[JobResponse(**j.to_dict()) for j in manager.store.list(limit)])


@router.get("/metrics")
async def metrics():
    """Repository/runtime metrics -- reuses scripts/repo_metrics.py's existing
    computation rather than reimplementing it."""
    import sys
    import os

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from scripts.repo_metrics import build_metrics

    return build_metrics()
