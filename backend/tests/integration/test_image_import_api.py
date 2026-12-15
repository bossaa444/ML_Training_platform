"""Importing an image dataset over HTTP: a zip upload and a server folder, with logins on."""

import hashlib
import io
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests


def png(color: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 6), (color, 20, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


FILES: dict[str, bytes] = {
    f"{label}/{i}.png": png(i * 10 + shift)
    for label, shift in (("dog", 0), ("cat", 100))
    for i in range(3)
}


def zip_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buffer.getvalue()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        files_dirs=[tmp_path / "files"],
        auth_enabled=True,
        login_max_failures=50,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        gpu="off",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


def login(app_client: TestClient, name: str) -> TestClient:
    other = TestClient(app_client.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


class World:
    def __init__(self, client: TestClient) -> None:
        made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
        assert made.status_code == 201
        ids: dict[str, int] = {}
        for name in ("olga", "edda", "vera", "nora"):
            user = client.post("/api/users", json={"username": name, "password": PASSWORD})
            assert user.status_code == 201, user.text
            ids[name] = user.json()["id"]
        self.owner = login(client, "olga")
        self.editor = login(client, "edda")
        self.viewer = login(client, "vera")
        self.outsider = login(client, "nora")
        project = self.owner.post("/api/projects", json={"name": "Alpha"})
        assert project.status_code == 201, project.text
        self.project_id: int = project.json()["id"]
        for name, role in (("edda", "editor"), ("vera", "viewer")):
            added = self.owner.post(
                f"/api/projects/{self.project_id}/members",
                json={"user_id": ids[name], "role": role},
            )
            assert added.status_code == 201, added.text

    def upload(self, who: TestClient, body: bytes, filename: str = "pets.zip", **extra: Any) -> Any:
        params: dict[str, Any] = {"filename": filename, "project_id": self.project_id}
        params.update(extra)
        params = {k: v for k, v in params.items() if v is not None}
        return who.post("/api/datasets/upload-images", params=params, content=body)

    def import_folder(self, who: TestClient, **body: Any) -> Any:
        payload = {
            "project_id": self.project_id,
            "name": "from folder",
            "root": 0,
            "path": "pets",
            **body,
        }
        return who.post("/api/datasets/import-images", json=payload)


@pytest.fixture
def world(client: TestClient) -> World:
    return World(client)


def make_folder(settings: Settings, name: str = "pets") -> Path:
    base = (settings.files_roots[0] / name).resolve()
    for relative, data in FILES.items():
        target = base / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return base


def snapshot(folder: Path) -> dict[str, str]:
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_a_zip_upload_becomes_a_ready_image_dataset(
    world: World, client: TestClient, settings: Settings
) -> None:
    response = world.upload(world.editor, zip_bytes(FILES), name="My pets")
    assert response.status_code == 202, response.text
    ids = response.json()
    run_jobs(client, settings)
    detail = world.editor.get(f"/api/datasets/{ids['dataset_id']}").json()
    assert detail["kind"] == "image"
    assert detail["name"] == "My pets"
    version = detail["versions"][0]
    assert version["status"] == "ready", version
    assert version["rows"] == 6
    assert not any(settings.uploads_dir.glob("*.zip"))


def test_the_name_defaults_to_the_file_name(world: World) -> None:
    response = world.upload(world.editor, zip_bytes(FILES))
    assert response.status_code == 202
    detail = world.editor.get(f"/api/datasets/{response.json()['dataset_id']}").json()
    assert detail["name"] == "pets"


def test_a_project_is_required(world: World) -> None:
    response = world.editor.post(
        "/api/datasets/upload-images", params={"filename": "a.zip"}, content=b"PK"
    )
    assert response.status_code == 422
    assert response.json()["code"] == "project.required"


def test_a_viewer_cannot_upload_or_import(world: World, settings: Settings) -> None:
    make_folder(settings)
    for response in (
        world.upload(world.viewer, zip_bytes(FILES)),
        world.import_folder(world.viewer),
    ):
        assert response.status_code == 403
        assert response.json()["code"] == "auth.forbidden"


def test_an_outsider_does_not_find_the_project(world: World, settings: Settings) -> None:
    make_folder(settings)
    for response in (
        world.upload(world.outsider, zip_bytes(FILES)),
        world.import_folder(world.outsider),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "project.not_found"


def test_only_zip_files_are_accepted(world: World) -> None:
    response = world.upload(world.editor, b"x", filename="pets.tar")
    assert response.status_code == 415
    assert response.json()["code"] == "dataset.unsupported_type"


def test_an_archive_over_the_limit_is_refused(
    world: World, client: TestClient, settings: Settings
) -> None:
    settings.image_max_archive_bytes = 100
    response = world.upload(world.editor, zip_bytes(FILES))
    assert response.status_code == 413
    assert response.json()["code"] == "image.archive_too_large"
    assert not list(settings.uploads_dir.glob("*"))


def test_the_limit_is_also_enforced_while_streaming(
    world: World, client: TestClient, settings: Settings
) -> None:
    settings.image_max_archive_bytes = 100
    body = zip_bytes(FILES)

    def chunks() -> Iterator[bytes]:  # no Content-Length: chunked body
        yield body[:60]
        yield body[60:]

    response = world.editor.post(
        "/api/datasets/upload-images",
        params={"filename": "a.zip", "project_id": world.project_id},
        content=chunks(),
    )
    assert response.status_code == 413
    assert response.json()["code"] == "image.archive_too_large"
    assert not list(settings.uploads_dir.glob("*"))


def test_a_server_folder_is_imported_and_left_unchanged(
    world: World, client: TestClient, settings: Settings
) -> None:
    folder = make_folder(settings)
    before = snapshot(folder)
    response = world.import_folder(world.editor)
    assert response.status_code == 202, response.text
    run_jobs(client, settings)
    detail = world.editor.get(f"/api/datasets/{response.json()['dataset_id']}").json()
    assert detail["kind"] == "image"
    assert detail["name"] == "from folder"
    assert detail["versions"][0]["status"] == "ready", detail["versions"][0]
    assert detail["versions"][0]["rows"] == 6
    assert snapshot(folder) == before


@pytest.mark.parametrize("path", ["../outside", "..", "/etc", "C:\\Windows", "a\x00b"])
def test_a_folder_outside_the_root_is_refused(world: World, settings: Settings, path: str) -> None:
    make_folder(settings)
    (settings.files_roots[0].parent / "outside").mkdir(exist_ok=True)
    response = world.import_folder(world.editor, path=path)
    assert response.status_code == 422
    assert response.json()["code"] == "connector.path_not_allowed"


def test_an_unknown_root_or_missing_folder_is_refused(world: World, settings: Settings) -> None:
    make_folder(settings)
    unknown_root = world.import_folder(world.editor, root=5)
    assert unknown_root.status_code == 422
    assert unknown_root.json()["code"] == "connector.path_not_allowed"
    missing = world.import_folder(world.editor, path="nothing")
    assert missing.status_code == 422
    assert missing.json()["code"] == "connector.file_not_found"
    listed = world.editor.get("/api/datasets", params={"project_id": world.project_id}).json()
    assert listed["total"] == 0


def test_the_folder_list_shows_only_folders_under_the_roots(
    world: World, settings: Settings
) -> None:
    make_folder(settings)
    (settings.files_roots[0].parent / "outside").mkdir(exist_ok=True)
    response = world.editor.get("/api/files/folders")
    assert response.status_code == 200
    folders = response.json()
    assert {"root": 0, "path": "pets"} in folders
    assert {"root": 0, "path": ""} in folders
    assert all(f["root"] == 0 for f in folders)
    assert not any("outside" in f["path"] or ".." in f["path"] for f in folders)


def test_the_folder_list_is_closed_to_a_viewer(world: World) -> None:
    response = world.viewer.get("/api/files/folders")
    assert response.status_code == 403
    assert response.json()["code"] == "auth.forbidden"
