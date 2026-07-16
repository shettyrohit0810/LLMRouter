from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class RouteRequest(BaseModel):
    router: str = Field(..., description="Registered router name, e.g. 'knnrouter'")
    config_path: str = Field(..., description="Path to the router's YAML config")
    query: str = Field(..., min_length=1)


class RouteResponse(BaseModel):
    success: bool
    query: str
    model_name: Optional[str] = None
    routing_result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class InferRequest(BaseModel):
    router: str
    config_path: str
    query: str = Field(..., min_length=1)
    max_tokens: int = 512
    temperature: float = 0.01


class InferResponse(BaseModel):
    success: bool
    query: str
    response: Optional[str] = None
    model_name: Optional[str] = None
    error: Optional[str] = None
