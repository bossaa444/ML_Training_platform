# Feature: roles-projects, Property 5: ชื่อโปรเจคถูกต้องและไม่ซ้ำ
"""Property 5: ProjectService.create/rename succeed iff the stripped name is 1-80 characters long
and no other project has the same casefolded name; otherwise they raise ``project.name_invalid`` or
``project.name_taken``. After every step no two projects share a ``name_key``.

**Validates: Requirements 3.2, 3.3**
"""

import shutil
import tempfile
from pathlib import Path

from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule
from sqlalchemy import select

from mltp.access.projects import MAX_NAME, ProjectError, ProjectService
from mltp.access.tables import projects
from mltp.core.db import make_engine
from mltp.core.migrate import upgrade_schema

_ALPHABET = st.sampled_from(list("abAB xyXY\t") + list("กขคงสวัสดีไทยๆ"))
_FREE_NAME = st.text(alphabet=_ALPHABET, min_size=0, max_size=100)
# A small pool with case/space variants makes name collisions likely; the long ones sit on the
# 80/81 character boundary.
_POOL = st.sampled_from(["alpha", "ALPHA", "  Alpha  ", "beta", "Beta ", "สวัสดี", " สวัสดี "])
_BOUNDARY = st.sampled_from([80, 81]).flatmap(
    lambda n: st.tuples(st.sampled_from(["a", "A", "ก"]), st.sampled_from(["", " ", "  "])).map(
        lambda t: t[1] + t[0] * n + t[1]
    )
)
names = st.one_of(_FREE_NAME, _POOL, _BOUNDARY)


class ProjectNamesMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._dir = Path(tempfile.mkdtemp(prefix="mltp-project-names-"))
        self.engine = make_engine(self._dir / "metadata.db")
        upgrade_schema(self.engine)
        self.service = ProjectService(self.engine)
        self.model: dict[int, str] = {}  # project id -> expected name_key

    def teardown(self) -> None:
        self.engine.dispose()
        shutil.rmtree(self._dir, ignore_errors=True)

    @staticmethod
    def _expected_error(name: str, others: set[str]) -> str | None:
        clean = name.strip()
        if not 1 <= len(clean) <= MAX_NAME:
            return "project.name_invalid"
        if clean.casefold() in others:
            return "project.name_taken"
        return None

    @rule(name=names)
    def create(self, name: str) -> None:
        expected = self._expected_error(name, set(self.model.values()))
        try:
            created = self.service.create(name, None, None)
        except ProjectError as error:
            assert error.code == expected
            return
        assert expected is None
        assert created["name"] == name.strip()
        self.model[created["id"]] = name.strip().casefold()

    @rule(index=st.integers(min_value=0, max_value=100), name=names)
    def rename(self, index: int, name: str) -> None:
        if not self.model:
            return
        ids = sorted(self.model)
        project_id = ids[index % len(ids)]
        others = {key for pid, key in self.model.items() if pid != project_id}
        expected = self._expected_error(name, others)
        try:
            renamed = self.service.rename(project_id, name)
        except ProjectError as error:
            assert error.code == expected
            return
        assert expected is None
        assert renamed["name"] == name.strip()
        self.model[project_id] = name.strip().casefold()

    @invariant()
    def keys_unique_and_match_model(self) -> None:
        with self.engine.connect() as conn:
            rows = conn.execute(select(projects.c.id, projects.c.name_key)).all()
        keys = [row.name_key for row in rows]
        assert len(keys) == len(set(keys))
        assert {row.id: row.name_key for row in rows} == self.model


ProjectNamesMachine.TestCase.settings = settings(
    max_examples=100,
    stateful_step_count=20,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
TestProjectNames = ProjectNamesMachine.TestCase
