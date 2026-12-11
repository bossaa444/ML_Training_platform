"""Pure access policy: one function decides every permission question. No I/O."""

from __future__ import annotations

from enum import StrEnum


class GlobalRole(StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class ProjectRole(StrEnum):
    OWNER = "owner"
    EDITOR = "editor"
    VIEWER = "viewer"


class Action(StrEnum):
    READ = "read"
    EDIT = "edit"
    MANAGE = "manage"


class Decision(StrEnum):
    ALLOW = "allow"
    NOT_FOUND = "not_found"
    FORBIDDEN = "forbidden"


RANK: dict[ProjectRole, int] = {
    ProjectRole.VIEWER: 1,
    ProjectRole.EDITOR: 2,
    ProjectRole.OWNER: 3,
}

NEEDS: dict[Action, ProjectRole] = {
    Action.READ: ProjectRole.VIEWER,
    Action.EDIT: ProjectRole.EDITOR,
    Action.MANAGE: ProjectRole.OWNER,
}


def decide(global_role: GlobalRole, project_role: ProjectRole | None, action: Action) -> Decision:
    """Admin is always allowed. A member without a role in the project must not learn the
    resource exists (NOT_FOUND). A member with a role needs one at least as high as the action."""
    if global_role is GlobalRole.ADMIN:
        return Decision.ALLOW
    if project_role is None:
        return Decision.NOT_FOUND
    return Decision.ALLOW if RANK[project_role] >= RANK[NEEDS[action]] else Decision.FORBIDDEN
