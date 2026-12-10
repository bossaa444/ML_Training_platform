from datetime import datetime

from pydantic import BaseModel, Field


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1000)


class UserOut(BaseModel):
    id: int
    username: str
    created_at: datetime | None = None
    last_login_at: datetime | None = None


class StatusOut(BaseModel):
    enabled: bool
    setup_required: bool
    user: UserOut | None


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=1000)
    new: str = Field(min_length=1, max_length=1000)
