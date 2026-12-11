"""Who is asking, loaded fresh from the database on every request (no caching)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy import Engine, select

from mltp.access.policy import GlobalRole, ProjectRole
from mltp.access.tables import project_members
from mltp.auth.tables import users
from mltp.core.errors import ApiError
from mltp.settings import Settings


@dataclass(frozen=True)
class Principal:
    user_id: int | None
    username: str | None
    global_role: GlobalRole
    roles: Mapping[int, ProjectRole] = field(default_factory=dict)

    @property
    def is_admin(self) -> bool:
        return self.global_role is GlobalRole.ADMIN

    def role_in(self, project_id: int) -> ProjectRole | None:
        return self.roles.get(project_id)

    def visible(self, project_id: int | None = None) -> set[int] | None:
        """Project ids this principal may see. ``None`` means every project (admin, no filter)."""
        if project_id is None:
            return None if self.is_admin else set(self.roles)
        if self.is_admin or project_id in self.roles:
            return {project_id}
        return set()

    def can_edit_somewhere(self) -> bool:
        if self.is_admin:
            return True
        return any(r in (ProjectRole.OWNER, ProjectRole.EDITOR) for r in self.roles.values())


def _engine(request: Request) -> Engine:
    return cast(Engine, request.app.state.engine)


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_principal(
    request: Request,
    engine: Annotated[Engine, Depends(_engine)],
    settings: Annotated[Settings, Depends(_settings)],
) -> Principal:
    if not settings.auth_enabled:
        return Principal(user_id=None, username=None, global_role=GlobalRole.ADMIN, roles={})
    user_id = request.scope.get("state", {}).get("user_id")
    if user_id is None:
        raise ApiError(401, "auth.required")
    with engine.connect() as conn:
        row = conn.execute(
            select(users.c.username, users.c.role, users.c.disabled_at).where(users.c.id == user_id)
        ).first()
        if row is None or row.disabled_at is not None:
            raise ApiError(401, "auth.required")
        members = conn.execute(
            select(project_members.c.project_id, project_members.c.role).where(
                project_members.c.user_id == user_id
            )
        ).all()
    return Principal(
        user_id=int(user_id),
        username=str(row.username),
        global_role=GlobalRole(row.role),
        roles={int(m.project_id): ProjectRole(m.role) for m in members},
    )


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
