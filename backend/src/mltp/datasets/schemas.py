from datetime import datetime
from typing import Any

from pydantic import BaseModel


class JobBrief(BaseModel):
    id: int
    status: str
    progress: float
    stage: str | None


class ColumnOut(BaseModel):
    name: str
    type: str


class VersionOut(BaseModel):
    id: int
    dataset_id: int
    version: int
    status: str  # processing | ready | failed | cancelled
    original_filename: str
    source_bytes: int
    encoding: str | None
    rows: int | None
    columns: list[ColumnOut] | None
    size_bytes: int | None
    types_inferred: bool | None
    warnings: list[str]
    error_code: str | None
    error_detail: str | None
    created_at: datetime
    ready_at: datetime | None
    job: JobBrief | None


class DatasetOut(BaseModel):
    id: int
    name: str
    created_by: str | None
    created_at: datetime
    latest: VersionOut | None


class DatasetDetail(BaseModel):
    id: int
    name: str
    created_by: str | None
    created_at: datetime
    versions: list[VersionOut]


class DatasetList(BaseModel):
    items: list[DatasetOut]
    total: int


class RowsOut(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    total: int


class ProfileOut(BaseModel):
    status: str  # none | processing | ready | failed
    progress: float
    error_code: str | None
    job_id: int | None
    profile: dict[str, Any] | None


class UploadOut(BaseModel):
    dataset_id: int
    version_id: int
    job_id: int
