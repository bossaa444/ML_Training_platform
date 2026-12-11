"""Endpoint x role matrix, with logins on.

Four people act on ONE project: its owner, an editor, a viewer, and an outsider who is in no project
and is not an admin. Every endpoint that touches a project's data is called by each of them:

* read endpoints: owner, editor and viewer are let in; the outsider gets exactly the answer a
  request for an id that does not exist gets (same status, same code), so existence is not leaked.
* edit endpoints: owner and editor are let in; the viewer gets 403 ``auth.forbidden``; the
  outsider gets the not-found answer.
* manage endpoints (project and member changes): the owner is let in; editor and viewer get 403;
  the outsider gets 404.

Endpoints that delete something, or that would change the table for the next row, act on a
throwaway copy made for that one call. Endpoints that need a heavy body (train, predict-batch,
prepare) are called with a well-formed body; for the callers who are let in it is enough that the
answer is not a permission refusal (202, 409 or 422 are all fine there).
"""

import itertools
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mltp.jobs.context import JobContext
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings
from mltp.training.service import TrainingService

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
CSV = "id,x,label\n" + "".join(f"{i},{i % 9},{'a' if i % 9 > 4 else 'b'}\n" for i in range(1, 61))
ROW = {"id": 1, "x": 3}
MISSING = 999999
POOL = 4  # one throwaway dataset per caller, ready before the table runs
CALLERS = ("owner", "editor", "viewer", "outsider")
FORBIDDEN = "auth.forbidden"
SLEEP = {"seconds": 0, "steps": 1}


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    base = tmp_path_factory.mktemp("matrix")
    files = base / "files"
    files.mkdir()
    (files / "d.csv").write_text(CSV)
    return Settings(
        data_dir=base / "data",
        frontend_dir=base / "none",
        files_dirs=[files],
        auth_enabled=True,
        session_hours=2,
        login_max_failures=100,
        login_window_minutes=15,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
    )


@pytest.fixture(scope="module")
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def session_of(app_client: TestClient, name: str) -> TestClient:
    other = TestClient(app_client.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


class World:
    """One project with an owner, an editor, a viewer and an outsider, and one of each thing."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings
        self.counter = itertools.count(1)
        made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
        assert made.status_code == 201
        self.admin = client
        self.ids: dict[str, int] = {}
        for name in ("olga", "edda", "vera", "nora", "tara", "uma"):
            self.make_user(name)
        self.callers: dict[str, TestClient] = {
            "owner": session_of(client, "olga"),
            "editor": session_of(client, "edda"),
            "viewer": session_of(client, "vera"),
            "outsider": session_of(client, "nora"),
        }
        self.project_id = self.make_project()

        self.dataset_pool: list[int] = []
        for index in range(POOL + 1):
            self.dataset_pool.append(self.upload(f"p{index}.csv"))
        self.dataset_id = self.dataset_pool.pop()
        run_jobs(client, settings)

        created = self.callers["editor"].post(
            "/api/runs",
            json={
                "dataset_id": self.dataset_id,
                "target": "label",
                "model": "decision_tree",
                "features": ["id", "x"],
            },
        )
        assert created.status_code == 202, created.text
        self.run_id = int(created.json()["run_id"])
        self.experiment_id = int(created.json()["experiment_id"])
        run_jobs(client, settings)
        batch = self.callers["editor"].post(
            f"/api/models/{self.run_id}/predict-batch", json={"dataset_id": self.dataset_id}
        )
        assert batch.status_code == 202, batch.text
        self.job_id = int(batch.json()["job_id"])  # a finished prediction job
        run_jobs(client, settings)
        assert self.jobs.get(self.job_id)["status"] == "succeeded"  # type: ignore[index]

        made_connector = self.callers["editor"].post(
            "/api/connectors",
            json={"name": "files", "kind": "server_files", "config": {"path": "d.csv"},
                  "project_id": self.project_id},
        )  # fmt: skip
        assert made_connector.status_code == 201, made_connector.text
        self.connector_id = int(made_connector.json()["id"])
        self.queued_job_id = self.make_job()

    # ---- helpers ---------------------------------------------------------------------

    @property
    def jobs(self) -> JobService:
        return self.client.app.state.job_service  # type: ignore[no-any-return,attr-defined]

    @property
    def training(self) -> TrainingService:
        return TrainingService(self.client.app.state.engine)  # type: ignore[attr-defined]

    def make_user(self, name: str) -> int:
        user = self.admin.post("/api/users", json={"username": name, "password": PASSWORD})
        assert user.status_code == 201, user.text
        self.ids[name] = int(user.json()["id"])
        return self.ids[name]

    def make_project(self) -> int:
        """A new project owned by olga, with edda as editor and vera and tara as viewers."""
        owner = self.callers["owner"]
        project = owner.post("/api/projects", json={"name": f"Project {next(self.counter)}"})
        assert project.status_code == 201, project.text
        project_id = int(project.json()["id"])
        for name, role in (("edda", "editor"), ("vera", "viewer"), ("tara", "viewer")):
            added = owner.post(
                f"/api/projects/{project_id}/members",
                json={"user_id": self.ids[name], "role": role},
            )
            assert added.status_code == 201, added.text
        return project_id

    def upload(self, filename: str) -> int:
        uploaded = self.callers["editor"].post(
            "/api/datasets/upload",
            params={"filename": filename, "project_id": self.project_id},
            content=CSV.encode(),
        )
        assert uploaded.status_code == 202, uploaded.text
        return int(uploaded.json()["dataset_id"])

    def make_job(self) -> int:
        return self.jobs.enqueue("sleep", SLEEP, created_by="edda", project_id=self.project_id)

    def make_connector(self) -> int:
        created = self.callers["editor"].post(
            "/api/connectors",
            json={"name": "copy", "kind": "server_files", "config": {"path": "d.csv"},
                  "project_id": self.project_id},
        )  # fmt: skip
        assert created.status_code == 201, created.text
        return int(created.json()["id"])

    def make_run(self) -> int:
        """A run that has finished (a queued run cannot be deleted)."""
        run_id = self.training.create_run(
            experiment_id=self.experiment_id,
            dataset_version=1,
            model_id="random_forest",
            task="classification",
            task_guessed=False,
            target="label",
            features=["id", "x"],
            params={},
            test_size=0.2,
            seed=1,
            use_gpu=False,
        )
        self.training.mark_failed(run_id, "training.test")
        return run_id

    def make_experiment(self) -> int:
        number = next(self.counter)
        return self.training.experiment_for(self.dataset_id, f"target{number}", f"copy {number}")

    def fresh(self, resource: str) -> int:
        """A throwaway copy of ``resource`` that one destructive call may use up."""
        makers: dict[str, Callable[[], int]] = {
            "dataset": self.dataset_pool.pop,
            "connector": self.make_connector,
            "run": self.make_run,
            "experiment": self.make_experiment,
            "project": self.make_project,
            "job": self.make_job,
        }
        return makers[resource]()

    def main(self, resource: str) -> int:
        return {
            "dataset": self.dataset_id,
            "connector": self.connector_id,
            "run": self.run_id,
            "experiment": self.experiment_id,
            "project": self.project_id,
            "job": self.job_id,
        }[resource]


@pytest.fixture(scope="module")
def world(client: TestClient, settings: Settings) -> World:
    return World(client, settings)


# ---- the table ---------------------------------------------------------------------------

Built = tuple[str, dict[str, Any]]  # url and extra request arguments


@dataclass(frozen=True)
class Case:
    """One endpoint. ``build`` turns the id of the main resource (or of a missing one) into the
    request; ``fresh`` says the call destroys or changes it, so it gets a throwaway copy."""

    method: str
    template: str
    kind: str  # read, edit or manage
    resource: str  # which id goes into the request
    build: Callable[["World", int], Built]
    ok: frozenset[int] = frozenset({200})
    fresh: bool = False

    @property
    def label(self) -> str:
        return f"{self.method} {self.template}"


def plain(template: str, **extra: Any) -> Callable[["World", int], Built]:
    return lambda w, rid: (template.format(id=rid), dict(extra))


def with_world(template: str, **extra: Any) -> Callable[["World", int], Built]:
    """Like ``plain``, but the template may also name world fields such as ``{dataset}``."""

    def build(w: World, rid: int) -> Built:
        url = template.format(id=rid, dataset=w.dataset_id, tara=w.ids["tara"], uma=w.ids["uma"])
        return url, {k: v(w) if callable(v) else v for k, v in extra.items()}

    return build


def upload(w: World, rid: int) -> Built:
    return "/api/datasets/upload", {
        "params": {"filename": "n.csv", "project_id": rid},
        "content": CSV.encode(),
    }


def connector_create(w: World, rid: int) -> Built:
    body = {"name": "n", "kind": "server_files", "config": {"path": "d.csv"}, "project_id": rid}
    return "/api/connectors", {"json": body}


def job_create(w: World, rid: int) -> Built:
    return "/api/jobs", {"json": {"type": "sleep", "params": SLEEP, "project_id": rid}}


def run_create(w: World, rid: int) -> Built:
    body = {"dataset_id": rid, "target": "label", "model": "decision_tree", "features": ["id", "x"]}
    return "/api/runs", {"json": body}


def rename(w: World, rid: int) -> Built:
    return f"/api/projects/{rid}", {"json": {"name": f"Renamed {next(w.counter)}"}}


HEAVY = frozenset({200, 202, 409, 422})  # the permission check passed; the body is not the point
ROWS = "/api/datasets/{id}/versions/1/rows"
PROFILE = "/api/datasets/{id}/versions/1/profile"
RECIPE = {"json": {"recipe": {"steps": []}}}
MEMBERS = "/api/projects/{id}/members"
MEMBER = "/api/projects/{id}/members/{tara}"

CASES: list[Case] = [
    # datasets
    Case("GET", "/api/datasets/{id}", "read", "dataset", plain("/api/datasets/{id}")),
    Case("GET", ROWS, "read", "dataset", plain(ROWS)),
    Case("GET", PROFILE, "read", "dataset", plain(PROFILE)),
    Case("POST", "/api/datasets/upload", "edit", "project", upload, frozenset({202})),
    Case("POST", PROFILE, "edit", "dataset", plain(PROFILE), frozenset({202})),
    Case("POST", ROWS.replace("rows", "prepare/preview"), "edit", "dataset",
         plain(ROWS.replace("rows", "prepare/preview"), **RECIPE), HEAVY),
    Case("POST", ROWS.replace("rows", "prepare"), "edit", "dataset",
         plain(ROWS.replace("rows", "prepare"), **RECIPE), HEAVY),
    # connectors
    Case("GET", "/api/connectors/{id}", "read", "connector", plain("/api/connectors/{id}")),
    Case("POST", "/api/connectors", "edit", "project", connector_create, frozenset({201})),
    Case("POST", "/api/connectors/{id}/test", "edit", "connector",
         plain("/api/connectors/{id}/test"), HEAVY),
    Case("POST", "/api/connectors/{id}/fetch", "edit", "connector",
         plain("/api/connectors/{id}/fetch"), frozenset({202})),
    Case("DELETE", "/api/connectors/{id}", "edit", "connector", plain("/api/connectors/{id}"),
         frozenset({204}), fresh=True),
    # training
    Case("GET", "/api/experiments/{id}", "read", "experiment", plain("/api/experiments/{id}")),
    Case("GET", "/api/runs/{id}", "read", "run", plain("/api/runs/{id}")),
    Case("POST", "/api/training/suggest-task", "read", "dataset",
         lambda w, rid: ("/api/training/suggest-task", {"json": {"dataset_id": rid,
                                                                 "target": "label"}})),
    Case("POST", "/api/runs", "edit", "dataset", run_create, frozenset({202})),
    # serving
    Case("GET", "/api/models/{id}", "read", "run", plain("/api/models/{id}")),
    Case("POST", "/api/models/{id}/predict", "read", "run",
         plain("/api/models/{id}/predict", json={"rows": [ROW]})),
    Case("GET", "/api/models/{id}/download", "read", "run", plain("/api/models/{id}/download")),
    Case("GET", "/api/predictions/{id}/download", "read", "job",
         plain("/api/predictions/{id}/download")),
    Case("POST", "/api/models/{id}/predict-batch", "edit", "run",
         with_world("/api/models/{id}/predict-batch", json=lambda w: {"dataset_id": w.dataset_id}),
         frozenset({202})),
    # jobs
    Case("GET", "/api/jobs/{id}", "read", "job", plain("/api/jobs/{id}")),
    Case("GET", "/api/jobs/{id}/events", "read", "job", plain("/api/jobs/{id}/events")),
    Case("POST", "/api/jobs", "edit", "project", job_create, frozenset({201})),
    Case("POST", "/api/jobs/{id}/cancel", "edit", "job", plain("/api/jobs/{id}/cancel"),
         frozenset({200}), fresh=True),
    # housekeeping
    Case("DELETE", "/api/datasets/{id}", "edit", "dataset", plain("/api/datasets/{id}"),
         frozenset({204}), fresh=True),
    Case("DELETE", "/api/experiments/{id}", "edit", "experiment",
         plain("/api/experiments/{id}"), frozenset({204}), fresh=True),
    Case("DELETE", "/api/runs/{id}", "edit", "run", plain("/api/runs/{id}"),
         frozenset({204}), fresh=True),
    # projects and members
    Case("GET", "/api/projects/{id}", "read", "project", plain("/api/projects/{id}")),
    Case("GET", MEMBERS, "read", "project", plain(MEMBERS)),
    Case("PATCH", "/api/projects/{id}", "manage", "project", rename, fresh=True),
    Case("DELETE", "/api/projects/{id}", "manage", "project", plain("/api/projects/{id}"),
         frozenset({204}), fresh=True),
    Case("POST", MEMBERS, "manage", "project",
         with_world(MEMBERS, json=lambda w: {"user_id": w.ids["uma"], "role": "viewer"}),
         frozenset({201}), fresh=True),
    Case("PATCH", MEMBER, "manage", "project",
         with_world(MEMBER, json={"role": "editor"}), fresh=True),
    Case("DELETE", MEMBER, "manage", "project", with_world(MEMBER), frozenset({204}), fresh=True),
]  # fmt: skip


PAIRS = list(itertools.product(CASES, CALLERS))


@pytest.mark.parametrize(("case", "caller"), PAIRS, ids=[f"{c.label} [{w}]" for c, w in PAIRS])
def test_endpoint_by_role(world: World, case: Case, caller: str) -> None:
    who = world.callers[caller]
    rid = world.fresh(case.resource) if case.fresh else world.main(case.resource)
    url, kwargs = case.build(world, rid)

    response = who.request(case.method, url, **kwargs)

    if caller == "outsider":
        missing_url, missing_kwargs = case.build(world, MISSING)
        missing = who.request(case.method, missing_url, **missing_kwargs)
        assert missing.status_code == 404, (missing.status_code, missing.text)
        assert response.status_code == missing.status_code, response.text
        assert response.json()["code"] == missing.json()["code"]
        assert missing.json()["code"] != FORBIDDEN
        return
    refused = case.kind == "manage" and caller != "owner"
    refused = refused or (case.kind == "edit" and caller == "viewer")
    if refused:
        assert response.status_code == 403, (response.status_code, response.text)
        assert response.json()["code"] == FORBIDDEN
        return
    assert response.status_code in case.ok, (response.status_code, response.text)


# ---- lists: the outsider sees nothing, the rest see the project's things -------------------


def test_lists_show_the_project_to_its_members_and_nothing_to_the_outsider(world: World) -> None:
    for caller in ("owner", "editor", "viewer"):
        who = world.callers[caller]
        for path in ("/api/datasets", "/api/connectors", "/api/runs", "/api/experiments"):
            listed = who.get(path)
            assert listed.status_code == 200, path
            assert listed.json()["total"] >= 1, (caller, path)
        assert who.get("/api/jobs").json()["total"] >= 1
        assert who.get("/api/jobs/summary").status_code == 200
        assert who.get("/api/datasets/recipes").status_code == 200
        projects = who.get("/api/projects").json()
        assert world.project_id in [p["id"] for p in projects]

    outsider = world.callers["outsider"]
    for path in ("/api/datasets", "/api/connectors", "/api/runs", "/api/experiments", "/api/jobs"):
        assert outsider.get(path).json() == {"items": [], "total": 0}, path
        asked = outsider.get(path, params={"project_id": world.project_id})
        assert asked.json() == {"items": [], "total": 0}, path
    assert outsider.get("/api/datasets/recipes").json() == []
    summary = outsider.get("/api/jobs/summary").json()
    assert sum(v for v in summary.values() if isinstance(v, int)) == 0
    assert world.project_id not in [p["id"] for p in outsider.get("/api/projects").json()]


# ---- (a) a change of role or an account being disabled takes effect on the next request ----


def test_a_role_change_and_a_removal_apply_to_the_next_request(world: World) -> None:
    project_id = world.make_project()  # olga owns it; edda is an editor
    owner, editor = world.callers["owner"], world.callers["editor"]
    body = {"name": "n", "kind": "server_files", "config": {"path": "d.csv"},
            "project_id": project_id}  # fmt: skip

    assert editor.post("/api/connectors", json=body).status_code == 201

    demoted = owner.patch(
        f"/api/projects/{project_id}/members/{world.ids['edda']}", json={"role": "viewer"}
    )
    assert demoted.status_code == 200, demoted.text
    refused = editor.post("/api/connectors", json=body)
    assert refused.status_code == 403
    assert refused.json()["code"] == FORBIDDEN
    assert editor.get(f"/api/projects/{project_id}").status_code == 200

    removed = owner.delete(f"/api/projects/{project_id}/members/{world.ids['edda']}")
    assert removed.status_code == 204
    gone = editor.get(f"/api/projects/{project_id}")
    assert gone.status_code == 404
    assert gone.json()["code"] == "project.not_found"


def test_disabling_a_user_ends_their_access(world: World) -> None:
    dora = world.make_user("dora")
    added = world.callers["owner"].post(
        f"/api/projects/{world.make_project()}/members", json={"user_id": dora, "role": "editor"}
    )
    # the project above is new, so dora is added to a project nobody else uses
    assert added.status_code == 201, added.text
    session = session_of(world.client, "dora")
    assert session.get("/api/projects").status_code == 200

    disabled = world.admin.patch(f"/api/users/{dora}", json={"disabled": True})
    assert disabled.status_code == 200, disabled.text

    assert session.get("/api/projects").status_code == 401
    assert session.get("/api/auth/me").status_code == 401


# ---- (b) a follow-up job stays in the project of the job that queued it --------------------


def test_a_follow_up_job_stays_in_the_project_of_the_first_job(world: World) -> None:
    first = world.jobs.enqueue("sleep", SLEEP, created_by="edda", project_id=world.project_id)
    context = JobContext(world.jobs, first, world.settings)

    follow_up = context.enqueue("sleep", SLEEP)

    record = world.jobs.get(follow_up)
    assert record is not None
    assert record["project_id"] == world.project_id
    assert record["created_by"] == "edda"
    # end to end: the profile an upload queues is in the project of the upload
    jobs = world.callers["viewer"].get("/api/jobs", params={"limit": 200}).json()["items"]
    profiles = [j for j in jobs if j["type"] == "profile_dataset"]
    assert profiles
    assert {j["project_id"] for j in profiles} == {world.project_id}


# ---- (c) listing the server's files needs edit rights somewhere ----------------------------


def test_server_files_need_edit_rights_in_some_project(world: World) -> None:
    for caller in ("owner", "editor"):
        assert world.callers[caller].get("/api/connectors/server-files").status_code == 200
    for caller in ("viewer", "outsider"):
        response = world.callers[caller].get("/api/connectors/server-files")
        assert response.status_code == 403
        assert response.json()["code"] == FORBIDDEN
