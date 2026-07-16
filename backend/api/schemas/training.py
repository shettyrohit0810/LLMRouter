from pydantic import BaseModel, Field


class TrainRequest(BaseModel):
    router: str = Field(..., description="Registered, trainable router name")
    config_path: str = Field(..., description="Path to the training YAML config")
    device: str = Field("cpu", pattern="^(cpu|cuda|auto)$")


class TrainAcceptedResponse(BaseModel):
    job_id: str
    status: str = "queued"
