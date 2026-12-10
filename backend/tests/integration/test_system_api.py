from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mltp.main import create_app
from mltp.settings import Settings
from mltp.system.stats import folder_bytes


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "none")
    with TestClient(create_app(settings)) as client:
        yield client


def test_the_system_page_gets_processor_memory_disk_and_queue(client: TestClient) -> None:
    (client.app.state.settings.uploads_dir / "x.bin").write_bytes(b"x" * 1500)  # type: ignore[attr-defined]

    body = client.get("/api/system/stats").json()

    assert body["cpu"]["cores"] >= 1 and 0 <= body["cpu"]["percent"] <= 100
    assert body["memory"]["total_bytes"] > 0
    assert 0 <= body["memory"]["used_bytes"] <= body["memory"]["total_bytes"]
    assert body["disk"]["free_bytes"] > 0 and body["disk"]["total_bytes"] > 0
    assert body["disk"]["kept_bytes"]["uploads"] == 1500
    assert set(body["disk"]["kept_bytes"]) == {"datasets", "uploads", "runs", "predictions", "tmp"}
    assert body["disk"]["database_bytes"] > 0
    assert isinstance(body["gpus"], list)
    assert body["queue"] == {"queued": 0, "running": 0, "succeeded": 0, "failed": 0, "cancelled": 0}
    assert body["version"]


def test_the_size_of_a_folder_counts_the_files_inside_it(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "one.bin").write_bytes(b"1" * 10)
    (tmp_path / "two.bin").write_bytes(b"2" * 5)

    assert folder_bytes(tmp_path) == 15
    assert folder_bytes(tmp_path / "missing") == 0
