import io
import os
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import project_of
from mltp.connectors.errors import ConnectorError
from mltp.connectors.files import list_folders, resolve_folder
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings
from mltp.vision import ingest
from mltp.vision.ingest import IngestImagesParams, run_ingest_images

THAI = "แมว"


def png(color: int = 10) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 6), (color, 20, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


def jpg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (5, 7), (200, 20, 30)).save(buffer, format="JPEG")
    return buffer.getvalue()


LABELED: dict[str, bytes] = {
    **{f"{label}/{i}.png": png(i * 10) for label in ("dog", THAI) for i in range(3)},
    "bird/a.jpg": jpg(),
    "bird/b.jpeg": jpg(),
}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        files_dirs=[tmp_path / "files"],
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def make_folder(base: Path, files: dict[str, bytes]) -> Path:
    for name, data in files.items():
        target = base / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return base


def start(client: TestClient, source: dict[str, Any]) -> tuple[int, int, int]:
    engine = client.app.state.engine  # type: ignore[attr-defined]
    dataset_id, version_id = DatasetService(engine).create_upload(
        name="images",
        original_filename="images.zip",
        source_bytes=1,
        raw_path="",
        encoding_choice="auto",
        project_id=project_of(client),
        kind="image",
    )
    job_id = JobService(engine).enqueue(
        "ingest_images",
        {"version_id": version_id, "source": source},
        project_id=project_of(client),
    )
    return dataset_id, version_id, job_id


def run(client: TestClient, settings: Settings, source: dict[str, Any]) -> tuple[int, int, int]:
    ids = start(client, source)
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings).run_once()
    return ids


def version_of(client: TestClient, dataset_id: int) -> dict[str, Any]:
    return client.get(f"/api/datasets/{dataset_id}").json()["versions"][0]  # type: ignore[no-any-return]


def manifest(settings: Settings, dataset_id: int) -> list[tuple[Any, ...]]:
    path = settings.datasets_dir / str(dataset_id) / "v1" / "data.parquet"
    con = duckdb.connect()
    try:
        return con.execute(
            f"SELECT path, label, width, height, bytes FROM read_parquet('{path.as_posix()}') "
            "ORDER BY path"
        ).fetchall()
    finally:
        con.close()


def images_dir(settings: Settings, dataset_id: int) -> Path:
    return settings.datasets_dir / str(dataset_id) / "v1" / "images"


def failed(client: TestClient, settings: Settings, dataset_id: int, code: str) -> None:
    version = version_of(client, dataset_id)
    assert version["status"] == "failed"
    assert version["error_code"] == code
    assert not images_dir(settings, dataset_id).exists()
    assert not (settings.datasets_dir / str(dataset_id) / "v1" / "data.parquet").exists()


# ---- zip ------------------------------------------------------------------------------------


def test_labeled_zip_is_copied_and_described_by_the_manifest(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    archive = make_zip(tmp_path / "up.zip", LABELED)

    dataset_id, _, job_id = run(client, settings, {"kind": "zip", "path": str(archive)})

    version = version_of(client, dataset_id)
    assert version["status"] == "ready"
    assert version["rows"] == 8
    assert version["warnings"] == []
    assert version["encoding"] == "n/a"
    assert [c["name"] for c in version["columns"]] == ["path", "label", "width", "height", "bytes"]
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "succeeded"
    assert not archive.exists()  # the temporary zip is deleted

    rows = manifest(settings, dataset_id)
    assert len(rows) == 8
    base = images_dir(settings, dataset_id)
    assert all((base / r[0]).is_file() for r in rows)
    assert sorted(p.name for p in base.iterdir()) == ["0", "1", "2"]  # bird, dog, แมว sorted
    by_label = {r[1] for r in rows}
    assert by_label == {"dog", THAI, "bird"}
    bird = [r for r in rows if r[1] == "bird"]
    assert {r[0].split("/")[0] for r in bird} == {"0"}
    assert {Path(r[0]).suffix for r in bird} == {".jpg"}
    assert all(r[4] == (base / r[0]).stat().st_size for r in rows)
    assert version["size_bytes"] == sum(r[4] for r in rows)


def test_wrapping_folder_is_ignored(client: TestClient, settings: Settings, tmp_path: Path) -> None:
    files = {f"pets/{name}": data for name, data in LABELED.items()}
    archive = make_zip(tmp_path / "up.zip", files)

    dataset_id, _, _ = run(client, settings, {"kind": "zip", "path": str(archive)})

    assert {r[1] for r in manifest(settings, dataset_id)} == {"dog", THAI, "bird"}


def test_skipped_files_become_warnings_and_corrupt_images_are_dropped(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    files = {
        **LABELED,
        "dog/notes.txt": b"hello",
        "dog/.hidden.png": png(),
        "dog/broken.png": b"not an image at all",
    }
    archive = make_zip(tmp_path / "up.zip", files)

    dataset_id, _, _ = run(client, settings, {"kind": "zip", "path": str(archive)})

    version = version_of(client, dataset_id)
    assert version["status"] == "ready"
    assert version["rows"] == 8
    assert sorted(version["warnings"]) == [
        "image.skipped.corrupt:1",
        "image.skipped.hidden:1",
        "image.skipped.unsupported:1",
    ]


def test_flat_zip_has_no_labels(client: TestClient, settings: Settings, tmp_path: Path) -> None:
    archive = make_zip(tmp_path / "up.zip", {f"{i}.png": png(i) for i in range(3)})

    dataset_id, _, _ = run(client, settings, {"kind": "zip", "path": str(archive)})

    rows = manifest(settings, dataset_id)
    assert [r[1] for r in rows] == [None, None, None]
    assert all(r[0].startswith("_/") for r in rows)


@pytest.mark.parametrize(
    ("files", "code"),
    [
        ({"a.png": png(), "dog/1.png": png(), "dog/2.png": png()}, "image.mixed_layout"),
        ({"dog/1.png": png(), "dog/2.png": png()}, "image.too_few_classes"),
        (
            {"dog/1.png": png(), "dog/2.png": png(), "cat/1.png": png()},
            "image.class_too_small",
        ),
        ({"readme.txt": b"x"}, "image.no_images"),
        (
            {"dog/1.png": png(), "dog/2.png": png(), "cat/1.png": png(), "cat/2.png": b"junk"},
            "image.class_too_small",  # found only after the broken image was dropped
        ),
    ],
)
def test_unusable_layouts_fail_and_leave_nothing(
    client: TestClient, settings: Settings, tmp_path: Path, files: dict[str, bytes], code: str
) -> None:
    archive = make_zip(tmp_path / "up.zip", files)

    dataset_id, _, job_id = run(client, settings, {"kind": "zip", "path": str(archive)})

    failed(client, settings, dataset_id, code)
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "failed"
    assert not archive.exists()


def test_cancel_midway_leaves_no_files(
    client: TestClient, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ingest, "CHECK_EVERY", 1)
    archive = make_zip(tmp_path / "up.zip", LABELED)
    dataset_id, version_id, job_id = start(client, {"kind": "zip", "path": str(archive)})
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    ctx = JobContext(service, job_id, settings)
    calls = {"n": 0}

    def cancel_after_three() -> bool:
        calls["n"] += 1
        return calls["n"] > 3

    monkeypatch.setattr(ctx, "cancel_requested", cancel_after_three)

    with pytest.raises(JobCancelled):
        run_ingest_images(
            ctx,
            IngestImagesParams.model_validate(
                {"version_id": version_id, "source": {"kind": "zip", "path": str(archive)}}
            ),
        )

    assert version_of(client, dataset_id)["status"] == "cancelled"
    assert not (settings.datasets_dir / str(dataset_id) / "v1").exists()
    assert not archive.exists()


# ---- folder ---------------------------------------------------------------------------------


def listing(base: Path) -> list[tuple[str, int, int]]:
    return sorted(
        (p.relative_to(base).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
        for p in base.rglob("*")
    )


def test_folder_import_never_touches_the_source(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    source = make_folder(tmp_path / "files" / "pets", LABELED)
    before = listing(tmp_path / "files")

    dataset_id, _, _ = run(client, settings, {"kind": "folder", "root": 0, "path": "pets"})

    assert version_of(client, dataset_id)["status"] == "ready"
    assert listing(tmp_path / "files") == before
    assert source.is_dir()


def test_version_survives_the_source_folder_being_deleted(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    source = make_folder(tmp_path / "files" / "pets", LABELED)
    dataset_id, _, _ = run(client, settings, {"kind": "folder", "root": 0, "path": "pets"})
    import shutil

    shutil.rmtree(source)

    rows = manifest(settings, dataset_id)
    assert len(rows) == 8
    assert all((images_dir(settings, dataset_id) / r[0]).is_file() for r in rows)
    assert version_of(client, dataset_id)["status"] == "ready"


def test_folder_outside_the_roots_is_rejected_by_the_job(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    make_folder(tmp_path / "outside", LABELED)
    (tmp_path / "files").mkdir(exist_ok=True)

    dataset_id, _, _ = run(client, settings, {"kind": "folder", "root": 0, "path": "../outside"})

    failed(client, settings, dataset_id, "connector.path_not_allowed")
    assert (tmp_path / "outside").is_dir()


def test_folder_that_does_not_exist_fails(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    (tmp_path / "files").mkdir(exist_ok=True)

    dataset_id, _, _ = run(client, settings, {"kind": "folder", "root": 0, "path": "nope"})

    failed(client, settings, dataset_id, "connector.file_not_found")


# ---- resolve_folder and list_folders ----------------------------------------------------------


def test_resolve_folder(tmp_path: Path) -> None:
    root = tmp_path / "root"
    (root / "a" / "b").mkdir(parents=True)
    (root / "file.txt").write_text("x")
    (tmp_path / "other").mkdir()
    roots = [root]

    assert resolve_folder(roots, 0, "") == root.resolve()
    assert resolve_folder(roots, 0, ".") == root.resolve()
    assert resolve_folder(roots, 0, "a/b") == (root / "a" / "b").resolve()
    for bad in ("../other", "a/../../other", str(tmp_path / "other"), "a\x00"):
        with pytest.raises(ConnectorError) as raised:
            resolve_folder(roots, 0, bad)
        assert raised.value.code == "connector.path_not_allowed"
    with pytest.raises(ConnectorError) as raised:
        resolve_folder(roots, 1, "a")
    assert raised.value.code == "connector.path_not_allowed"
    for missing in ("zzz", "file.txt"):
        with pytest.raises(ConnectorError) as raised:
            resolve_folder(roots, 0, missing)
        assert raised.value.code == "connector.file_not_found"


def test_list_folders_is_depth_limited_and_skips_outside_links(tmp_path: Path) -> None:
    root = tmp_path / "root"
    (root / "a" / "b" / "c" / "d").mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    try:
        os.symlink(tmp_path / "outside", root / "link", target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available")

    found = [f["path"] for f in list_folders([root])]

    assert found == ["", "a", "a/b", "a/b/c"]
