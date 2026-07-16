from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Unified health check -- shadows openclaw_router's own /health once mounted
    (see backend/app.py's mount-order comment for why this one wins)."""
    return {"status": "ok"}
