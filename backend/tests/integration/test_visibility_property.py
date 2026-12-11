# Feature: roles-projects, Property 6: รายการแสดงเฉพาะโปรเจคที่มองเห็น
"""Property 6: every list shows only what the user can see.

For random users, projects, memberships and resources, and for any user and optional project filter
(including a project the user cannot see), each list equals an in-memory reference filter and the
job summary equals the counts of the reference job list.
**Validates: Requirements 3.6, 6.7, 6.8, 6.9**
"""

import shutil
import tempfile
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import Engine, delete, insert

from mltp.access.policy import GlobalRole, ProjectRole
from mltp.access.principal import Principal
from mltp.access.projects import ProjectService
from mltp.access.tables import project_members, projects
from mltp.auth.tables import users
from mltp.connectors.crypto import SecretBox
from mltp.connectors.service import ConnectorService
from mltp.connectors.tables import connectors
from mltp.core.db import make_engine
from mltp.core.migrate import upgrade_schema
from mltp.datasets.service import DatasetService
from mltp.datasets.tables import dataset_versions, datasets
from mltp.jobs.service import JobService
from mltp.jobs.tables import STATUSES, jobs
from mltp.training.service import TrainingService
from mltp.training.tables import experiments, runs

NOW = datetime(2024, 1, 1)
BIG = 10_000


@st.composite
def worlds(draw: st.DrawFn) -> dict[str, Any]:
    n_projects = draw(st.integers(1, 4))
    n_users = draw(st.integers(2, 4))
    pids = list(range(1, n_projects + 1))
    admin_flags = [draw(st.booleans()) for _ in range(n_users)]
    members = draw(
        st.sets(
            st.tuples(
                st.integers(0, n_users - 1),
                st.sampled_from(pids),
                st.sampled_from(["owner", "editor", "viewer"]),
            ),
            max_size=8,
        )
    )
    # one role per (user, project)
    unique = {(u, p): r for u, p, r in sorted(members)}
    dataset_specs = [
        (
            p,
            draw(st.booleans()),  # has a recipe version
            [
                draw(st.integers(0, 2)) for _ in range(draw(st.integers(0, 2)))
            ],  # runs per experiment
        )
        for p in pids
        for _ in range(draw(st.integers(0, 3)))
    ]
    connector_projects = [p for p in pids for _ in range(draw(st.integers(0, 3)))]
    job_specs = [
        (p, draw(st.sampled_from(STATUSES)))
        for p in [*pids, None]
        for _ in range(draw(st.integers(0, 3)))
    ]
    return {
        "n_projects": n_projects,
        "admin_flags": admin_flags,
        "members": unique,
        "datasets": dataset_specs,
        "connectors": connector_projects,
        "jobs": job_specs,
        "filter": None,
    }


def _clear(engine: Engine) -> None:
    with engine.begin() as conn:
        for table in (
            runs,
            experiments,
            dataset_versions,
            connectors,
            datasets,
            jobs,
            project_members,
            projects,
            users,
        ):
            conn.execute(delete(table))


def _populate(engine: Engine, world: dict[str, Any]) -> dict[str, Any]:
    """Insert the world; return the reference rows (ids and the project each belongs to)."""
    ref: dict[str, Any] = {"datasets": {}, "recipes": [], "connectors": {}, "experiments": {}}
    ref["runs"] = {}
    ref["jobs"] = {}
    with engine.begin() as conn:
        for i, is_admin in enumerate(world["admin_flags"], start=1):
            conn.execute(
                insert(users).values(
                    id=i,
                    username=f"u{i}",
                    username_key=f"u{i}",
                    password_hash="x",  # noqa: S106 - not a real credential
                    created_at=NOW,
                    role="admin" if is_admin else "member",
                )
            )
        for p in range(1, world["n_projects"] + 1):
            conn.execute(
                insert(projects).values(id=p, name=f"p{p}", name_key=f"p{p}", created_at=NOW)
            )
        for (u, p), role in world["members"].items():
            conn.execute(
                insert(project_members).values(project_id=p, user_id=u + 1, role=role, added_at=NOW)
            )
        for p, has_recipe, run_counts in world["datasets"]:
            d = conn.execute(
                insert(datasets).values(name="d", project_id=p, created_at=NOW)
            ).inserted_primary_key
            assert d is not None
            ds_id = int(d[0])
            ref["datasets"][ds_id] = p
            if has_recipe:
                conn.execute(
                    insert(dataset_versions).values(
                        dataset_id=ds_id,
                        version=1,
                        status="ready",
                        original_filename="a.csv",
                        source_bytes=1,
                        warnings=[],
                        recipe={"steps": []},
                        created_at=NOW,
                    )
                )
                ref["recipes"].append(ds_id)
            for e, n_runs in enumerate(run_counts):
                ex = conn.execute(
                    insert(experiments).values(
                        name="e", dataset_id=ds_id, target=f"t{e}", created_at=NOW
                    )
                ).inserted_primary_key
                assert ex is not None
                ex_id = int(ex[0])
                ref["experiments"][ex_id] = p
                for _ in range(n_runs):
                    r = conn.execute(
                        insert(runs).values(
                            experiment_id=ex_id,
                            dataset_version=1,
                            status="succeeded",
                            model_id="m",
                            task="classification",
                            task_guessed=False,
                            target=f"t{e}",
                            features=[],
                            params={},
                            test_size=0.2,
                            seed=1,
                            use_gpu=False,
                            created_at=NOW,
                        )
                    ).inserted_primary_key
                    assert r is not None
                    ref["runs"][int(r[0])] = p
        for p in world["connectors"]:
            c = conn.execute(
                insert(connectors).values(
                    name="c", kind="url", config={}, project_id=p, created_at=NOW
                )
            ).inserted_primary_key
            assert c is not None
            ref["connectors"][int(c[0])] = p
        for p, status in world["jobs"]:
            j = conn.execute(
                insert(jobs).values(
                    type="t",
                    params={},
                    status=status,
                    progress=0.0,
                    log="",
                    cancel_requested=False,
                    project_id=p,
                    created_at=NOW,
                    updated_at=NOW,
                    version=0,
                )
            ).inserted_primary_key
            assert j is not None
            ref["jobs"][int(j[0])] = (p, status)
    return ref


def _principal(world: dict[str, Any], user: int) -> Principal:
    is_admin = world["admin_flags"][user]
    roles = {p: ProjectRole(r) for (u, p), r in world["members"].items() if u == user}
    return Principal(
        user_id=user + 1,
        username=f"u{user + 1}",
        global_role=GlobalRole.ADMIN if is_admin else GlobalRole.MEMBER,
        roles=roles,
    )


def _expected_visible(world: dict[str, Any], user: int) -> set[int] | None:
    """The reference rule written out independently of ``Principal.visible``."""
    everything = set(range(1, world["n_projects"] + 1))
    allowed = (
        everything
        if world["admin_flags"][user]
        else {p for (u, p) in world["members"] if u == user}
    )
    flt = world["filter"]
    return allowed if flt is None else allowed & {flt}


def _ids(items: Sequence[dict[str, Any]], key: str = "id") -> list[int]:
    return sorted(int(item[key]) for item in items)


def _pick(mapping: dict[int, Any], keep: set[int], proj: Any = lambda v: v) -> list[int]:
    return sorted(k for k, v in mapping.items() if proj(v) in keep)


@settings(
    max_examples=75,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
@given(data=st.data())
def test_lists_show_only_visible_projects(data: st.DataObject) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="mltp-visibility-"))
    engine = make_engine(tmp / "metadata.db")
    try:
        upgrade_schema(engine)
        box = SecretBox(Fernet.generate_key())
        ds_service = DatasetService(engine)
        conn_service = ConnectorService(engine, box)
        tr_service = TrainingService(engine)
        job_service = JobService(engine)
        project_service = ProjectService(engine)

        # Draw a handful of worlds per engine so the migration cost is paid once.
        for _ in range(10):
            world = data.draw(worlds())
            _clear(engine)
            ref = _populate(engine, world)
            for user in range(len(world["admin_flags"])):
                principal = _principal(world, user)
                flt = data.draw(
                    st.one_of(st.none(), st.integers(1, world["n_projects"] + 2)), label="filter"
                )
                world["filter"] = flt
                keep = _expected_visible(world, user)
                assert keep is not None
                scope = principal.visible(flt)

                assert _ids(project_service.list_for(principal, flt)) == sorted(keep)
                items, total = ds_service.list_datasets(limit=BIG, project_ids=scope)
                assert _ids(items) == _pick(ref["datasets"], keep)
                assert total == len(items)
                recipes = ds_service.list_recipes(limit=BIG, project_ids=scope)
                assert sorted(int(r["dataset_id"]) for r in recipes) == sorted(
                    d for d in ref["recipes"] if ref["datasets"][d] in keep
                )
                items, total = conn_service.list(limit=BIG, project_ids=scope)
                assert _ids(items) == _pick(ref["connectors"], keep)
                assert total == len(items)
                items, total = tr_service.list_experiments(limit=BIG, project_ids=scope)
                assert _ids(items) == _pick(ref["experiments"], keep)
                assert total == len(items)
                items, total = tr_service.list_runs(limit=BIG, project_ids=scope)
                assert _ids(items) == _pick(ref["runs"], keep)
                assert total == len(items)

                # Jobs without a project (project_id NULL) are seen only without any scope.
                if scope is None:
                    expected_jobs = sorted(ref["jobs"])
                else:
                    expected_jobs = _pick(ref["jobs"], keep, lambda v: v[0])
                items, total = job_service.list_jobs(limit=BIG, project_ids=scope)
                assert _ids(items) == expected_jobs
                assert total == len(expected_jobs)
                counts = Counter(ref["jobs"][j][1] for j in expected_jobs)
                assert job_service.summary(scope) == {s: counts.get(s, 0) for s in STATUSES}
    finally:
        engine.dispose()
        shutil.rmtree(tmp, ignore_errors=True)
