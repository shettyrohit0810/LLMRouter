"""Generic background-job abstraction.

Every long-running backend operation (training, benchmarking, and future
work like embedding generation) goes through this same Job/JobStore/
JobManager stack rather than being implemented ad hoc per endpoint. The
JobStore is a Protocol specifically so Phase 4 can swap InMemoryJobStore for
a Redis-backed one without any client-visible API change (see
docs/migration/phase2_to_phase3.md).
"""

import time
import traceback
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Protocol


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Job:
    job_id: str
    job_type: str  # "train" | "benchmark" | "benchmark_compare"
    status: JobStatus = JobStatus.QUEUED
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: Optional[int] = None  # 0-100 when available
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
        }


class JobStore(Protocol):
    """Interface every job-storage backend must satisfy (in-memory now, Redis-backed
    possible later without changing JobManager or any endpoint)."""

    def create(self, job_type: str) -> Job: ...
    def get(self, job_id: str) -> Optional[Job]: ...
    def update(self, job: Job) -> None: ...
    def list(self, limit: int = 50) -> List[Job]: ...


class InMemoryJobStore:
    """Phase 3's only JobStore implementation. Process-local, not persisted --
    acceptable for a single-process backend with no infrastructure beyond
    itself, per this phase's explicit "no Redis/Celery/Postgres yet" scope."""

    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}

    def create(self, job_type: str) -> Job:
        job = Job(job_id=str(uuid.uuid4()), job_type=job_type)
        self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def update(self, job: Job) -> None:
        self._jobs[job.job_id] = job

    def list(self, limit: int = 50) -> List[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:limit]


class JobManager:
    """Submits work through the JobStore rather than executing it directly --
    FastAPI route handlers call JobManager.submit(), never the JobStore or the
    underlying llmrouter function directly, so the execution mechanism
    (BackgroundTasks now, a real worker queue later) can change without
    touching endpoint code."""

    def __init__(self, store: JobStore):
        self.store = store

    def submit(self, job_type: str, fn: Callable[[], Dict[str, Any]]) -> Job:
        """Create a job and return it immediately (still QUEUED). Call
        `run(job.job_id, fn)` from a BackgroundTasks callback to execute it."""
        return self.store.create(job_type)

    def run(self, job_id: str, fn: Callable[[], Dict[str, Any]]) -> None:
        """Execute `fn`, updating the job's status/result/error/timestamps.
        Intended to be handed to FastAPI's BackgroundTasks, not called inline
        during request handling."""
        job = self.store.get(job_id)
        if job is None:
            return
        job.status = JobStatus.RUNNING
        job.started_at = time.time()
        self.store.update(job)
        try:
            result = fn()
            job.status = JobStatus.COMPLETED
            job.result = result
        except Exception as exc:
            job.status = JobStatus.FAILED
            # Never expose a raw traceback to API clients (Milestone 6's rule) --
            # store it here for server-side logs/debugging only, expose just the message.
            job.error = str(exc)
            self._log_traceback(job_id, exc)
        finally:
            job.completed_at = time.time()
            self.store.update(job)

    @staticmethod
    def _log_traceback(job_id: str, exc: Exception) -> None:
        import logging

        logging.getLogger("backend.jobs").error(
            "Job %s failed: %s\n%s", job_id, exc, traceback.format_exc()
        )


# Module-level singleton -- one JobManager per process, matching the
# single-deployable-unit architecture (no shared state across processes needed
# since Phase 3 explicitly stays single-process/in-memory).
_job_manager: Optional[JobManager] = None


def get_job_manager() -> JobManager:
    global _job_manager
    if _job_manager is None:
        _job_manager = JobManager(InMemoryJobStore())
    return _job_manager
