from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    type: str
    project_id: int | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class JobOut(BaseModel):
    id: int
    type: str
    status: str
    progress: float
    stage: str | None
    log: str
    error_code: str | None
    error_detail: str | None
    result: dict[str, Any] | None
    cancel_requested: bool
    created_by: str | None
    project_id: int | None = None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime
    version: int


class JobList(BaseModel):
    items: list[JobOut]
    total: int


class JobSummary(BaseModel):
    queued: int
    running: int
    succeeded: int
    failed: int
    cancelled: int
