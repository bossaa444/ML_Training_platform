from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ProjectRoleName = Literal["owner", "editor", "viewer"]


class ProjectIn(BaseModel):
    # Length is checked by the service, which answers project.name_invalid (422)
    name: str


class ProjectOut(BaseModel):
    id: int
    name: str
    role: ProjectRoleName | None = None
    created_at: datetime | None = None


class MemberIn(BaseModel):
    user_id: int
    role: ProjectRoleName


class MemberRole(BaseModel):
    role: ProjectRoleName


class MemberOut(BaseModel):
    user_id: int
    username: str
    role: ProjectRoleName
    disabled: bool = False
