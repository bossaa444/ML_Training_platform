from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["admin", "member"]


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1000)
    # Only used when an admin adds an account; ignored by login and setup
    role: Role = "member"


class UserOut(BaseModel):
    id: int
    username: str
    role: Role = "member"
    disabled: bool = False
    created_at: datetime | None = None
    last_login_at: datetime | None = None


class UserListItem(BaseModel):
    """A row of ``GET /api/users``. A non-admin gets only ``id``, ``username`` and ``disabled``;
    the other fields stay ``None`` and are left out of the response."""

    id: int
    username: str
    disabled: bool = False
    role: Role | None = None
    created_at: datetime | None = None
    last_login_at: datetime | None = None


class UserUpdate(BaseModel):
    role: Role | None = None
    disabled: bool | None = None


class StatusOut(BaseModel):
    enabled: bool
    setup_required: bool
    user: UserOut | None


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=1000)
    new: str = Field(min_length=1, max_length=1000)
