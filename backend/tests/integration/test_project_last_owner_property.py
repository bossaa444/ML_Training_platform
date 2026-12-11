# Feature: roles-projects, Property 4: ทุกโปรเจคมี owner อย่างน้อยหนึ่งคนเสมอ
"""Property 4: whatever sequence of add / change-role / remove member operations is made, the
project keeps at least one owner, and a refused change (``project.last_owner``) leaves the
project_members table untouched.

**Validates: Requirements 4.5**

Users are created through AuthService with a cheap argon2 hasher patched in (as in the last-admin
property test). Run size is limited (max_examples=50, stateful_step_count=20).
"""

import shutil
import tempfile
from pathlib import Path
from typing import Any
from unittest import mock

from argon2 import PasswordHasher
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule
from sqlalchemy import select

from mltp.access.policy import GlobalRole, ProjectRole
from mltp.access.projects import ProjectError, ProjectService
from mltp.access.tables import project_members
from mltp.auth import service as auth_service
from mltp.auth.service import AuthService
from mltp.core.db import make_engine
from mltp.core.migrate import upgrade_schema

PASSWORD = "correct-horse-1"  # noqa: S105 - a made-up password for the tests
USER_COUNT = 5


class LastOwnerMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._dir = Path(tempfile.mkdtemp(prefix="mltp-last-owner-"))
        self._hasher_patch = mock.patch.object(
            auth_service, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
        )
        self._hasher_patch.start()
        self.engine = make_engine(self._dir / "metadata.db")
        upgrade_schema(self.engine)
        auth = AuthService(self.engine)
        self.ids: list[int] = [auth.setup("admin", PASSWORD)["id"]]
        for n in range(1, USER_COUNT):
            self.ids.append(auth.create_user(f"user{n}", PASSWORD, GlobalRole.MEMBER)["id"])
        self.service = ProjectService(self.engine)
        # One project with one owner (the first user).
        self.project_id: int = self.service.create("demo", self.ids[0], "admin")["id"]

    def teardown(self) -> None:
        self._hasher_patch.stop()
        self.engine.dispose()
        shutil.rmtree(self._dir, ignore_errors=True)

    def _snapshot(self) -> list[tuple[Any, ...]]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(project_members).order_by(project_members.c.user_id)).all()
        return [tuple(row) for row in rows]

    def _pick(self, index: int) -> int:
        return self.ids[index % len(self.ids)]

    @rule(
        index=st.integers(min_value=0, max_value=100),
        role=st.sampled_from(list(ProjectRole)),
    )
    def add_member(self, index: int, role: ProjectRole) -> None:
        before = self._snapshot()
        try:
            self.service.add_member(self.project_id, self._pick(index), role)
        except ProjectError as error:
            # already a member: nothing may change
            assert error.code == "project.already_member"
            assert self._snapshot() == before

    @rule(
        index=st.integers(min_value=0, max_value=100),
        role=st.sampled_from(list(ProjectRole)),
    )
    def change_role(self, index: int, role: ProjectRole) -> None:
        before = self._snapshot()
        try:
            self.service.set_member_role(self.project_id, self._pick(index), role)
        except ProjectError as error:
            assert error.code in ("project.last_owner", "project.member_not_found")
            assert self._snapshot() == before

    @rule(index=st.integers(min_value=0, max_value=100))
    def remove_member(self, index: int) -> None:
        before = self._snapshot()
        try:
            self.service.remove_member(self.project_id, self._pick(index))
        except ProjectError as error:
            assert error.code in ("project.last_owner", "project.member_not_found")
            assert self._snapshot() == before

    @invariant()
    def has_owner(self) -> None:
        owners = [
            m for m in self.service.members(self.project_id) if m["role"] == ProjectRole.OWNER.value
        ]
        assert len(owners) >= 1


LastOwnerMachine.TestCase.settings = settings(
    max_examples=50,
    stateful_step_count=20,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
TestLastOwner = LastOwnerMachine.TestCase
