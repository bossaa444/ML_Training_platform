from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Kind = Literal["database", "rest_api", "server_files"]


class FilesConfig(BaseModel):
    root: int = Field(default=0, ge=0)  # which of the allowed folders
    path: str = Field(min_length=1, max_length=1000)  # inside that folder
    sheet: str | None = Field(default=None, max_length=255)  # Excel only


class DatabaseSecret(BaseModel):
    password: str | None = Field(default=None, max_length=1000)


class RestSecret(BaseModel):
    """Headers (for example ``Authorization``) and query parameters (for example an API key)."""

    headers: dict[str, str] = Field(default_factory=dict, max_length=50)
    params: dict[str, str] = Field(default_factory=dict, max_length=50)


class ConnectorIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    kind: Kind
    config: dict[str, Any]
    secret: dict[str, Any] = Field(default_factory=dict)
    project_id: int | None = None  # required; a missing one is answered with project.required


class ConnectorOut(BaseModel):
    """What the interface may see. Passwords and tokens never appear here, only their names."""

    id: int
    name: str
    project_id: int
    kind: Kind
    config: dict[str, Any]
    secret_fields: list[str]
    dataset_id: int | None
    created_at: datetime
    last_fetched_at: datetime | None


class ConnectorList(BaseModel):
    items: list[ConnectorOut]
    total: int


class PreviewOut(BaseModel):
    columns: list[str]
    rows: list[list[Any]]


class FetchCreated(BaseModel):
    job_id: int
    dataset_id: int
    version: int


class ServerFile(BaseModel):
    root: int
    path: str
    bytes: int
