from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mltp.main import create_app
from mltp.settings import Settings


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    build = tmp_path / "build"
    (build / "_app").mkdir(parents=True)
    (build / "index.html").write_text("<html>app</html>")
    (build / "_app" / "main.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("top secret")
    settings = Settings(data_dir=tmp_path / "data", frontend_dir=build)
    return TestClient(create_app(settings))


def test_root_serves_index(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "app" in response.text


def test_existing_asset_is_served(client: TestClient) -> None:
    response = client.get("/_app/main.js")
    assert response.status_code == 200
    assert response.text == "console.log(1)"


def test_client_side_route_falls_back_to_index(client: TestClient) -> None:
    response = client.get("/datasets/42")
    assert response.status_code == 200
    assert "app" in response.text


def test_api_routes_still_win_over_fallback(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/does-not-exist").status_code == 404


def test_path_traversal_does_not_leak_files(client: TestClient) -> None:
    response = client.get("/..%2Fsecret.txt")
    assert "top secret" not in response.text
    response = client.get("/%2e%2e/secret.txt")
    assert "top secret" not in response.text
