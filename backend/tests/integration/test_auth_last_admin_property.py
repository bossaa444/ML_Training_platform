# Feature: roles-projects, Property 3: มี Admin ที่ใช้งานได้อย่างน้อยหนึ่งคนเสมอ
"""Property 3: whatever sequence of role/disable/enable changes is made, at least one enabled admin
remains, and a refused change (``users.last_admin``) leaves the users table untouched.

**Validates: Requirements 1.7**

Argon2 is slow, so the module-level hasher of the auth service is replaced by a cheap one for the
duration of each run, and the run size is limited (max_examples=50, stateful_step_count=15).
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

from mltp.access.policy import GlobalRole
from mltp.auth import service as auth_service
from mltp.auth.service import AuthError, AuthService
from mltp.auth.tables import users
from mltp.core.db import make_engine
from mltp.core.migrate import upgrade_schema

PASSWORD = "correct-horse-1"  # noqa: S105 - a made-up password for the tests


class LastAdminMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._dir = Path(tempfile.mkdtemp(prefix="mltp-last-admin-"))
        self._hasher_patch = mock.patch.object(
            auth_service, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
        )
        self._hasher_patch.start()
        self.engine = make_engine(self._dir / "metadata.db")
        upgrade_schema(self.engine)
        self.service = AuthService(self.engine)
        self.ids: list[int] = [self.service.setup("admin", PASSWORD)["id"]]
        self.counter = 0

    def teardown(self) -> None:
        self._hasher_patch.stop()
        self.engine.dispose()
        shutil.rmtree(self._dir, ignore_errors=True)

    def _snapshot(self) -> list[tuple[Any, ...]]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(users).order_by(users.c.id)).all()
        return [tuple(row) for row in rows]

    def _update(self, index: int, **changes: Any) -> None:
        user_id = self.ids[index % len(self.ids)]
        before = self._snapshot()
        try:
            self.service.update_user(user_id, **changes)
        except AuthError as error:
            assert error.code == "users.last_admin"
            assert self._snapshot() == before

    @rule(role=st.sampled_from(list(GlobalRole)))
    def create_user(self, role: GlobalRole) -> None:
        self.counter += 1
        created = self.service.create_user(f"user{self.counter}", PASSWORD, role)
        self.ids.append(created["id"])

    @rule(index=st.integers(min_value=0, max_value=100), role=st.sampled_from(list(GlobalRole)))
    def set_role(self, index: int, role: GlobalRole) -> None:
        self._update(index, role=role)

    @rule(index=st.integers(min_value=0, max_value=100))
    def disable(self, index: int) -> None:
        self._update(index, disabled=True)

    @rule(index=st.integers(min_value=0, max_value=100))
    def enable(self, index: int) -> None:
        self._update(index, disabled=False)

    @invariant()
    def has_enabled_admin(self) -> None:
        active_admins = [
            u
            for u in self.service.list_users()
            if u["role"] == GlobalRole.ADMIN.value and not u["disabled"]
        ]
        assert len(active_admins) >= 1


LastAdminMachine.TestCase.settings = settings(
    max_examples=50,
    stateful_step_count=15,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
TestLastAdmin = LastAdminMachine.TestCase
