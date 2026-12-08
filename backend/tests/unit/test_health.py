from fastapi.testclient import TestClient

from mltp import __version__
from mltp.main import create_app
from mltp.settings import Settings


def make_client(tmp_path):  # type: ignore[no-untyped-def]
    settings = Settings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "missing")
    return TestClient(create_app(settings))


def test_health_reports_ok_and_version(tmp_path):  # type: ignore[no-untyped-def]
    response = make_client(tmp_path).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_unknown_api_route_is_404_without_frontend(tmp_path):  # type: ignore[no-untyped-def]
    assert make_client(tmp_path).get("/api/nope").status_code == 404
