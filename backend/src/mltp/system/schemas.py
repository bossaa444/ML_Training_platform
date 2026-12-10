from typing import Any

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str


class CpuOut(BaseModel):
    percent: float
    cores: int


class MemoryOut(BaseModel):
    total_bytes: int
    used_bytes: int
    percent: float


class DiskOut(BaseModel):
    total_bytes: int
    used_bytes: int
    free_bytes: int
    kept_bytes: dict[str, int]
    database_bytes: int


class StatsOut(BaseModel):
    version: str
    cpu: CpuOut
    memory: MemoryOut
    disk: DiskOut
    gpus: list[dict[str, Any]]
    queue: dict[str, int]
