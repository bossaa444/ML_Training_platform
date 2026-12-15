"""Reading an image dataset over HTTP, with logins on: detail, profile, rows, pictures, and the
table-only endpoints that must refuse it."""

import io
import json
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
THAI = "แมว"
CSV = "id,name,temp\n" + "".join(f"{i},item {i % 4},{i * 1.5}\n" for i in range(1, 41))
RECIPE = {
    "recipe": {"steps": [{"op": "filter", "conditions": [{"column": "id", "op": "not_null"}]}]}
}
# Images are stored as <class index>/<n>.<ext>, classes sorted: bird=0, dog=1, THAI=2.
BIG = "0/1.jpg"  # bird/a.jpg, 600x300
DOG = "1/1.png"  # dog/0.png, 10x20


def encode(size: tuple[int, int], fmt: str, mode: str = "RGB") -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, (200, 30, 40, 128) if mode == "RGBA" else (200, 30, 40)).save(
        buffer, format=fmt
    )
    return buffer.getvalue()


def make_zip() -> bytes:
    files: dict[str, bytes] = {
        **{f"dog/{i}.png": encode((10 + i * 10, 20), "PNG") for i in range(3)},
        **{f"{THAI}/{i}.png": encode((50, 20), "PNG", "RGBA") for i in range(2)},
        "bird/a.jpg": encode((600, 300), "JPEG"),
        "bird/b.jpeg": encode((400, 100), "JPEG"),
    }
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
    """A project with an editor, a viewer and an outsider; one image dataset and one table."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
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

        images = self.editor.post(
            "/api/datasets/upload-images",
            params={"filename": "pets.zip", "project_id": self.project_id},
            content=make_zip(),
        )
        assert images.status_code == 202, images.text
        self.image_id: int = images.json()["dataset_id"]
        table = self.editor.post(
            "/api/datasets/upload",
            params={"filename": "d.csv", "project_id": self.project_id},
            content=CSV.encode(),
        )
        assert table.status_code == 202, table.text
        self.table_id: int = table.json()["dataset_id"]
        run_jobs(client, settings)

    def url(self, dataset_id: int, tail: str) -> str:
        return f"/api/datasets/{dataset_id}/versions/1/{tail}"

    def image(self, who: TestClient, path: str, dataset_id: int | None = None, **extra: Any) -> Any:
        return who.get(
            self.url(dataset_id or self.image_id, "image"), params={"path": path, **extra}
        )


@pytest.fixture
def world(client: TestClient, settings: Settings) -> World:
    return World(client, settings)


def test_the_dataset_detail_says_it_is_an_image_dataset(world: World) -> None:
    detail = world.viewer.get(f"/api/datasets/{world.image_id}").json()
    assert detail["kind"] == "image"
    assert detail["versions"][0]["status"] == "ready"
    assert detail["versions"][0]["rows"] == 7
    assert world.viewer.get(f"/api/datasets/{world.table_id}").json()["kind"] == "table"


def test_the_profile_describes_classes_sizes_and_formats(world: World) -> None:
    response = world.viewer.get(world.url(world.image_id, "profile"))
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["profile"] == {
        "kind": "image",
        "images": 7,
        "labeled": True,
        "classes": [
            {"label": "bird", "count": 2},
            {"label": "dog", "count": 3},
            {"label": THAI, "count": 2},
        ],
        "width": {"min": 10, "max": 600, "mean": 165.71, "median": 50.0},
        "height": {"min": 20, "max": 300, "mean": 71.43, "median": 20.0},
        "formats": {"jpeg": 2, "png": 5},
        "skipped": {},
    }


def test_the_profile_of_a_table_keeps_its_shape(world: World) -> None:
    body = world.viewer.get(world.url(world.table_id, "profile")).json()
    assert body["status"] == "ready"
    assert "kind" not in body["profile"]
    assert body["profile"]["columns"]


def test_skipped_images_are_reported_in_the_profile(
    world: World, client: TestClient, settings: Settings
) -> None:
    files = {
        "a/1.png": encode((8, 8), "PNG"),
        "a/2.png": encode((8, 8), "PNG"),
        "b/1.png": encode((8, 8), "PNG"),
        "b/2.png": encode((8, 8), "PNG"),
        "b/broken.png": b"not an image",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    made = world.editor.post(
        "/api/datasets/upload-images",
        params={"filename": "x.zip", "project_id": world.project_id},
        content=buffer.getvalue(),
    )
    assert made.status_code == 202, made.text
    run_jobs(client, settings)
    dataset_id = made.json()["dataset_id"]
    profile = world.viewer.get(world.url(dataset_id, "profile")).json()["profile"]
    assert profile["images"] == 4
    assert sum(profile["skipped"].values()) == 1


def test_rows_page_the_manifest_with_filter_and_sort(world: World) -> None:
    url = world.url(world.image_id, "rows")
    page = world.viewer.get(url, params={"limit": 3}).json()
    assert page["columns"] == ["path", "label", "width", "height", "bytes"]
    assert page["total"] == 7
    assert len(page["rows"]) == 3
    second = world.viewer.get(url, params={"limit": 3, "offset": 6}).json()
    assert len(second["rows"]) == 1

    flt = json.dumps([{"column": "label", "op": "eq", "value": THAI}])
    only = world.viewer.get(url, params={"filters": flt}).json()
    assert only["total"] == 2
    assert {row[1] for row in only["rows"]} == {THAI}

    ordered = world.viewer.get(url, params={"sort": "width", "desc": "true", "limit": 2}).json()
    assert [row[2] for row in ordered["rows"]] == [600, 400]


def test_the_thumbnail_is_a_small_jpeg(world: World) -> None:
    response = world.image(world.viewer, BIG)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, max-age=3600"
    picture = Image.open(io.BytesIO(response.content))
    assert picture.format == "JPEG"
    assert max(picture.size) <= 256
    assert picture.size == (256, 128)
    assert world.image(world.viewer, BIG, size="thumb").content == response.content


def test_a_small_image_is_not_enlarged_and_alpha_is_flattened(world: World) -> None:
    small = Image.open(io.BytesIO(world.image(world.viewer, DOG).content))
    assert small.size == (10, 20)
    alpha = world.image(world.viewer, "2/1.png")
    assert alpha.status_code == 200
    assert Image.open(io.BytesIO(alpha.content)).mode == "RGB"


def test_the_full_image_is_the_original_file(world: World, settings: Settings) -> None:
    response = world.image(world.viewer, BIG, size="full")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    original = settings.datasets_dir / str(world.image_id) / "v1" / "images" / BIG
    assert response.content == original.read_bytes()
    png = world.image(world.viewer, DOG, size="full")
    assert png.headers["content-type"] == "image/png"


def test_a_bad_size_is_refused(world: World) -> None:
    assert world.image(world.viewer, BIG, size="huge").status_code == 422


def test_a_missing_file_or_version_is_not_found(world: World) -> None:
    missing = world.image(world.viewer, "0/99.jpg")
    assert missing.status_code == 404
    assert missing.json()["code"] == "image.not_found"
    folder = world.image(world.viewer, "0")
    assert folder.status_code == 404
    assert folder.json()["code"] == "image.not_found"
    other = world.viewer.get(
        f"/api/datasets/{world.image_id}/versions/9/image", params={"path": BIG}
    )
    assert other.status_code == 404
    assert other.json()["code"] == "dataset.version_not_found"


@pytest.mark.parametrize(
    "path",
    [
        "../data.parquet",
        "0/../../data.parquet",
        "..",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "C:\\Windows\\win.ini",
        "..\\data.parquet",
        "0\\1.jpg",
        "0/1.jpg\x00.png",
        "",
    ],
)
def test_path_tricks_never_leave_the_images_folder(world: World, path: str) -> None:
    for size in ("thumb", "full"):
        response = world.image(world.viewer, path, size=size)
        assert response.status_code == 404, (path, response.text)
        assert response.json()["code"] == "image.not_found"


def test_the_manifest_is_not_served_as_an_image(world: World, settings: Settings) -> None:
    folder = settings.datasets_dir / str(world.image_id) / "v1" / "images"
    (folder / "0" / "note.txt").write_text("hi")
    assert world.image(world.viewer, "0/note.txt", size="full").status_code == 404


def test_an_outsider_cannot_tell_the_dataset_exists(world: World) -> None:
    hidden = world.image(world.outsider, BIG)
    nothing = world.image(world.outsider, BIG, dataset_id=99999)
    assert hidden.status_code == nothing.status_code == 404
    assert hidden.json()["code"] == nothing.json()["code"] == "dataset.not_found"
    assert world.outsider.get(world.url(world.image_id, "profile")).status_code == 404
    assert world.outsider.get(world.url(world.image_id, "rows")).status_code == 404


def test_the_image_endpoint_needs_a_login(client: TestClient, world: World) -> None:
    anonymous = TestClient(client.app)
    assert world.image(anonymous, BIG).status_code == 401


def test_prepare_is_refused_for_an_image_dataset(world: World) -> None:
    for tail, call in (("prepare/preview", "preview"), ("prepare", "save")):
        response = world.editor.post(world.url(world.image_id, tail), json=RECIPE)
        assert response.status_code == 409, (call, response.text)
        assert response.json()["code"] == "dataset.not_for_images"


def test_permission_errors_win_over_the_image_check(world: World) -> None:
    for tail in ("prepare/preview", "prepare"):
        viewer = world.viewer.post(world.url(world.image_id, tail), json=RECIPE)
        assert viewer.status_code == 403
        outsider = world.outsider.post(world.url(world.image_id, tail), json=RECIPE)
        assert outsider.status_code == 404
        assert outsider.json()["code"] == "dataset.not_found"


def test_a_table_dataset_still_prepares_and_has_no_images(world: World) -> None:
    assert (
        world.editor.post(world.url(world.table_id, "prepare/preview"), json=RECIPE).status_code
        == 200
    )
    response = world.image(world.viewer, "x.png", dataset_id=world.table_id)
    assert response.status_code == 409
    assert response.json()["code"] == "dataset.not_image"
