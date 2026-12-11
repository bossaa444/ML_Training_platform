"""Projects and their members.

Every change that could leave a project without an owner is checked and applied in one
transaction, so two requests cannot race each other into an ownerless project.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from mltp.access.policy import ProjectRole
from mltp.access.principal import Principal
from mltp.access.tables import project_members, projects
from mltp.auth.tables import users
from mltp.connectors.tables import connectors
from mltp.datasets.tables import datasets
from mltp.jobs.tables import QUEUED, RUNNING, TERMINAL, jobs

Record = dict[str, Any]

MAX_NAME = 80


class ProjectError(Exception):
    """``code`` is an API error code the frontend translates."""

    def __init__(self, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value else None


def check_name(name: str) -> tuple[str, str]:
    """The name to store and its unique key, or ``project.name_invalid``."""
    clean = name.strip()
    if not 1 <= len(clean) <= MAX_NAME:
        raise ProjectError("project.name_invalid", {"max": MAX_NAME})
    return clean, clean.casefold()


def _project(row: Any, role: str | None = None) -> Record:
    return {
        "id": row["id"],
        "name": row["name"],
        "role": role,
        "created_at": _aware(row["created_at"]),
    }


class ProjectService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    # ---- helpers ---------------------------------------------------------------------

    @staticmethod
    def _row(conn: Connection, project_id: int) -> Any:
        row = conn.execute(select(projects).where(projects.c.id == project_id)).mappings().first()
        if row is None:
            raise ProjectError("project.not_found")
        return row

    @staticmethod
    def _name_taken(conn: Connection, key: str, except_id: int | None = None) -> bool:
        query = select(projects.c.id).where(projects.c.name_key == key)
        if except_id is not None:
            query = query.where(projects.c.id != except_id)
        return conn.execute(query).first() is not None

    @staticmethod
    def _owner_count(conn: Connection, project_id: int, except_user: int | None = None) -> int:
        query = (
            select(func.count())
            .select_from(project_members)
            .where(
                project_members.c.project_id == project_id,
                project_members.c.role == ProjectRole.OWNER.value,
            )
        )
        if except_user is not None:
            query = query.where(project_members.c.user_id != except_user)
        return int(conn.execute(query).scalar_one())

    @staticmethod
    def _member_row(conn: Connection, project_id: int, user_id: int) -> Any:
        return (
            conn.execute(
                select(project_members).where(
                    project_members.c.project_id == project_id,
                    project_members.c.user_id == user_id,
                )
            )
            .mappings()
            .first()
        )

    def _member(self, conn: Connection, project_id: int, user_id: int) -> Record:
        row = (
            conn.execute(
                select(
                    users.c.id,
                    users.c.username,
                    users.c.disabled_at,
                    project_members.c.role,
                )
                .select_from(project_members.join(users, users.c.id == project_members.c.user_id))
                .where(
                    project_members.c.project_id == project_id,
                    project_members.c.user_id == user_id,
                )
            )
            .mappings()
            .one()
        )
        return {
            "user_id": row["id"],
            "username": row["username"],
            "role": row["role"],
            "disabled": row["disabled_at"] is not None,
        }

    # ---- projects --------------------------------------------------------------------

    def create(
        self, name: str, creator_user_id: int | None, creator_username: str | None
    ) -> Record:
        """Make a project. The creator becomes its owner (when there is a creator account)."""
        clean, key = check_name(name)
        try:
            with self.engine.begin() as conn:
                if self._name_taken(conn, key):
                    raise ProjectError("project.name_taken")
                now = _utcnow()
                pk = conn.execute(
                    insert(projects).values(
                        name=clean, name_key=key, created_by=creator_username, created_at=now
                    )
                ).inserted_primary_key
                if pk is None:
                    raise RuntimeError("insert did not return a primary key")
                project_id = int(pk[0])
                role: str | None = None
                if creator_user_id is not None:
                    conn.execute(
                        insert(project_members).values(
                            project_id=project_id,
                            user_id=creator_user_id,
                            role=ProjectRole.OWNER.value,
                            added_at=now,
                        )
                    )
                    role = ProjectRole.OWNER.value
        except IntegrityError as error:
            raise ProjectError("project.name_taken") from error
        return {"id": project_id, "name": clean, "role": role, "created_at": _aware(now)}

    def rename(self, project_id: int, name: str) -> Record:
        clean, key = check_name(name)
        try:
            with self.engine.begin() as conn:
                self._row(conn, project_id)
                if self._name_taken(conn, key, except_id=project_id):
                    raise ProjectError("project.name_taken")
                conn.execute(
                    update(projects)
                    .where(projects.c.id == project_id)
                    .values(name=clean, name_key=key)
                )
                row = self._row(conn, project_id)
        except IntegrityError as error:
            raise ProjectError("project.name_taken") from error
        return _project(row)

    def delete(self, project_id: int) -> None:
        """Delete an empty project: no datasets, no connectors, no queued or running jobs.
        Its finished jobs and its members go with it, in one transaction."""
        with self.engine.begin() as conn:
            self._row(conn, project_id)
            n_datasets = conn.execute(
                select(func.count())
                .select_from(datasets)
                .where(datasets.c.project_id == project_id)
            ).scalar_one()
            n_connectors = conn.execute(
                select(func.count())
                .select_from(connectors)
                .where(connectors.c.project_id == project_id)
            ).scalar_one()
            n_active = conn.execute(
                select(func.count())
                .select_from(jobs)
                .where(jobs.c.project_id == project_id, jobs.c.status.in_((QUEUED, RUNNING)))
            ).scalar_one()
            if n_datasets or n_connectors or n_active:
                raise ProjectError(
                    "project.not_empty",
                    {
                        "datasets": int(n_datasets),
                        "connectors": int(n_connectors),
                        "jobs": int(n_active),
                    },
                )
            conn.execute(
                delete(jobs).where(
                    jobs.c.project_id == project_id, jobs.c.status.in_(tuple(TERMINAL))
                )
            )
            conn.execute(delete(project_members).where(project_members.c.project_id == project_id))
            conn.execute(delete(projects).where(projects.c.id == project_id))

    def list_for(self, principal: Principal, project_id: int | None = None) -> list[Record]:
        """Projects the principal can see, with their role in each. An admin sees every project;
        where an admin is not a member the role shown is ``owner`` (admin may manage all)."""
        visible = principal.visible(project_id)
        if visible is not None and not visible:
            return []
        query = select(projects).order_by(projects.c.name_key, projects.c.id)
        if visible is not None:
            query = query.where(projects.c.id.in_(visible))
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().all()
        return [_project(r, self._role_for(principal, r["id"])) for r in rows]

    @staticmethod
    def _role_for(principal: Principal, project_id: int) -> str | None:
        role = principal.role_in(project_id)
        if role is not None:
            return role.value
        return ProjectRole.OWNER.value if principal.is_admin else None

    def get(self, project_id: int, principal: Principal | None = None) -> Record:
        with self.engine.connect() as conn:
            row = self._row(conn, project_id)
        role = self._role_for(principal, project_id) if principal else None
        return _project(row, role)

    # ---- members ---------------------------------------------------------------------

    def members(self, project_id: int) -> list[Record]:
        with self.engine.connect() as conn:
            self._row(conn, project_id)
            rows = (
                conn.execute(
                    select(
                        users.c.id,
                        users.c.username,
                        users.c.disabled_at,
                        project_members.c.role,
                    )
                    .select_from(
                        project_members.join(users, users.c.id == project_members.c.user_id)
                    )
                    .where(project_members.c.project_id == project_id)
                    .order_by(users.c.username_key, users.c.id)
                )
                .mappings()
                .all()
            )
        return [
            {
                "user_id": r["id"],
                "username": r["username"],
                "role": r["role"],
                "disabled": r["disabled_at"] is not None,
            }
            for r in rows
        ]

    def add_member(self, project_id: int, user_id: int, role: ProjectRole) -> Record:
        role_value = ProjectRole(role).value
        try:
            with self.engine.begin() as conn:
                self._row(conn, project_id)
                user = (
                    conn.execute(select(users.c.disabled_at).where(users.c.id == user_id))
                    .mappings()
                    .first()
                )
                if user is None or user["disabled_at"] is not None:
                    raise ProjectError("users.not_found")
                if self._member_row(conn, project_id, user_id) is not None:
                    raise ProjectError("project.already_member")
                conn.execute(
                    insert(project_members).values(
                        project_id=project_id,
                        user_id=user_id,
                        role=role_value,
                        added_at=_utcnow(),
                    )
                )
                return self._member(conn, project_id, user_id)
        except IntegrityError as error:
            raise ProjectError("project.already_member") from error

    def set_member_role(self, project_id: int, user_id: int, role: ProjectRole) -> Record:
        role_value = ProjectRole(role).value
        with self.engine.begin() as conn:
            self._row(conn, project_id)
            current = self._member_row(conn, project_id, user_id)
            if current is None:
                raise ProjectError("project.member_not_found")
            if (
                current["role"] == ProjectRole.OWNER.value
                and role_value != ProjectRole.OWNER.value
                and self._owner_count(conn, project_id, except_user=user_id) == 0
            ):
                raise ProjectError("project.last_owner")
            conn.execute(
                update(project_members)
                .where(
                    project_members.c.project_id == project_id,
                    project_members.c.user_id == user_id,
                )
                .values(role=role_value)
            )
            return self._member(conn, project_id, user_id)

    def remove_member(self, project_id: int, user_id: int) -> None:
        with self.engine.begin() as conn:
            self._row(conn, project_id)
            current = self._member_row(conn, project_id, user_id)
            if current is None:
                raise ProjectError("project.member_not_found")
            if (
                current["role"] == ProjectRole.OWNER.value
                and self._owner_count(conn, project_id, except_user=user_id) == 0
            ):
                raise ProjectError("project.last_owner")
            conn.execute(
                delete(project_members).where(
                    project_members.c.project_id == project_id,
                    project_members.c.user_id == user_id,
                )
            )
