import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import duckdb
import pandas as pd
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import project_of
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

TOKEN = "Bearer TOKEN-9f3a7c21"  # noqa: S105 - a made-up secret that the tests look for
KEY = "key-5c1d88e4"
ITEMS = 25
ORDERS = 3000


# ---- a small web API that checks who is asking -----------------------------------------------


class Api:
    """Serves ``ITEMS`` records three ways (pages, offsets, cursors) and notes what it was sent."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        records = [
            {
                "id": i,
                "name": f"item {i}",
                "price": i * 1.5,
                "user": {"city": ["Bangkok", "Chiang Mai"][i % 2], "age": 20 + i},
                "tags": ["a", "b"],
            }
            for i in range(1, ITEMS + 1)
        ]
        api = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                pass

            def do_GET(self) -> None:
                parts = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(parts.query).items()}
                api.requests.append(
                    {"path": parts.path, "query": query, "headers": dict(self.headers)}
                )
                if api.status != 200:
                    return self._send(api.status, {"error": "broken"})
                keyed = parts.path.startswith("/keyed")
                if (keyed and query.get("api_key") != KEY) or (
                    not keyed and self.headers.get("Authorization") != TOKEN
                ):
                    return self._send(401, {"error": "who are you"})
                size = int(query.get("size", 10))
                if parts.path.startswith("/pages"):
                    page = int(query.get("page", 1))
                    chunk = records[(page - 1) * size : page * size]
                    return self._send(200, {"data": {"items": chunk}})
                if parts.path.startswith("/offset"):
                    start = int(query.get("offset", 0))
                    return self._send(200, {"data": {"items": records[start : start + size]}})
                if parts.path.startswith("/cursor"):
                    start = int(query.get("cursor", 0))
                    following = start + size
                    return self._send(
                        200,
                        {
                            "data": {"items": records[start:following]},
                            "meta": {"next": following if following < ITEMS else None},
                        },
                    )
                if keyed:
                    return self._send(200, records[:5])
                return self._send(404, {"error": "no such path"})

            def _send(self, status: int, body: object) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def api() -> Iterator[Api]:
    server = Api()
    yield server
    server.close()


# ---- the app, with a folder of files to read -------------------------------------------------


@pytest.fixture
def files_dir(tmp_path: Path) -> Path:
    root = tmp_path / "files"
    root.mkdir()
    n = 400
    frame = pd.DataFrame(
        {
            "id": range(n),
            "temp": [20 + (i % 17) * 0.5 for i in range(n)],
            "site": [["north", "south"][i % 2] for i in range(n)],
            "ok": ["yes" if i % 17 < 8 else "no" for i in range(n)],
        }
    )
    frame.to_csv(root / "sensors.csv", index=False)
    con = duckdb.connect()
    con.register("frame", frame)
    con.execute(f"COPY frame TO '{(root / 'sensors.parquet').as_posix()}' (FORMAT parquet)")
    con.close()
    frame.head(50).to_excel(root / "sensors.xlsx", index=False)
    (root / "items.json").write_text(
        json.dumps([{"id": i, "name": f"n{i}", "geo": {"city": "x"}} for i in range(30)])
    )
    shop = sqlite3.connect(root / "shop.db")
    shop.execute("CREATE TABLE orders (id INTEGER, amount REAL, region TEXT, big TEXT)")
    shop.executemany(
        "INSERT INTO orders VALUES (?, ?, ?, ?)",
        [
            (i, (i * 37 % 100) / 4, ["n", "s", "e"][i % 3], "yes" if (i * 37 % 100) > 50 else "no")
            for i in range(ORDERS)
        ],
    )
    shop.commit()
    shop.close()
    (tmp_path / "secret.csv").write_text("a\n1\n")
    return root


@pytest.fixture
def settings(tmp_path: Path, files_dir: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        files_dirs=[files_dir],
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
        connector_chunk_rows=1000,
        connector_timeout_seconds=5,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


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


def create(client: TestClient, name: str, kind: str, config: dict[str, Any], **extra: Any) -> Any:
    body = {"name": name, "kind": kind, "config": config, "project_id": project_of(client)}
    return client.post("/api/connectors", json={**body, **extra})


def fetch(client: TestClient, settings: Settings, connector_id: int) -> dict[str, Any]:
    started = client.post(f"/api/connectors/{connector_id}/fetch")
    assert started.status_code == 202, started.text
    run_jobs(client, settings)
    return dict(started.json())


def version_of(client: TestClient, dataset_id: int, number: int = 1) -> dict[str, Any]:
    detail = client.get(f"/api/datasets/{dataset_id}").json()
    return next(v for v in detail["versions"] if v["version"] == number)  # type: ignore[no-any-return]


def rest_config(api: Api, path: str, **pagination: Any) -> dict[str, Any]:
    return {
        "url": f"{api.url}{path}",
        "records_path": "data.items",
        "pagination": {"size_param": "size", "page_size": 10, **pagination},
    }


# ---- files on the server ---------------------------------------------------------------------


def test_only_files_in_the_allowed_folder_are_offered(client: TestClient) -> None:
    listed = client.get("/api/connectors/server-files").json()

    assert {f["path"] for f in listed} == {
        "sensors.csv",
        "sensors.parquet",
        "sensors.xlsx",
        "items.json",
        "shop.db",
    }
    assert all(f["root"] == 0 for f in listed)


@pytest.mark.parametrize(
    ("path", "rows"),
    [("sensors.csv", 400), ("sensors.parquet", 400), ("sensors.xlsx", 50), ("items.json", 30)],
)
def test_each_kind_of_file_becomes_a_dataset(
    client: TestClient, settings: Settings, path: str, rows: int
) -> None:
    connector = create(client, "from file", "server_files", {"path": path})
    assert connector.status_code == 201

    started = fetch(client, settings, connector.json()["id"])

    version = version_of(client, started["dataset_id"])
    assert version["status"] == "ready", version
    assert version["rows"] == rows
    assert "id" in {c["name"] for c in version["columns"]}
    assert (
        client.get(f"/api/connectors/{connector.json()['id']}").json()["dataset_id"]
        == (started["dataset_id"])
    )


def test_a_refresh_adds_a_version_and_keeps_the_old_one(
    client: TestClient, settings: Settings, files_dir: Path
) -> None:
    connector_id = create(client, "sensors", "server_files", {"path": "sensors.csv"}).json()["id"]
    first = fetch(client, settings, connector_id)
    with (files_dir / "sensors.csv").open("a") as handle:
        handle.write("999,25.0,north,yes\n")

    second = fetch(client, settings, connector_id)

    assert second["dataset_id"] == first["dataset_id"]
    assert (first["version"], second["version"]) == (1, 2)
    assert version_of(client, first["dataset_id"], 1)["rows"] == 400
    assert version_of(client, first["dataset_id"], 2)["rows"] == 401
    assert client.get(f"/api/connectors/{connector_id}").json()["last_fetched_at"] is not None
    assert client.get("/api/datasets").json()["total"] == 1


@pytest.mark.parametrize(
    "path",
    [
        "../secret.csv",
        "sub/../../secret.csv",
        "..\\secret.csv",
        "/etc/passwd.csv",
        "C:\\Windows\\win.csv",
    ],
)
def test_a_path_outside_the_folder_is_refused_before_anything_is_saved(
    client: TestClient, path: str
) -> None:
    response = create(client, "sneaky", "server_files", {"path": path})

    assert response.status_code == 422
    assert response.json()["code"] == "connector.path_not_allowed"
    assert client.get("/api/connectors").json()["total"] == 0


def test_other_file_kinds_missing_files_and_folders_are_refused(client: TestClient) -> None:
    assert create(client, "x", "server_files", {"path": "run.exe"}).json()["code"] in (
        "connector.file_type_not_supported",
        "connector.file_not_found",
    )
    assert create(client, "x", "server_files", {"path": "nothing.csv"}).json()["code"] == (
        "connector.file_not_found"
    )
    assert (
        create(client, "x", "server_files", {"path": "sensors.csv", "root": 3}).json()["code"]
        == "connector.path_not_allowed"
    )


# ---- a database ------------------------------------------------------------------------------


def db_config(query: str, database: str = "shop.db") -> dict[str, Any]:
    return {"dialect": "sqlite", "database": database, "query": query}


def test_a_database_query_becomes_a_dataset_that_can_be_explored_and_trained_on(
    client: TestClient, settings: Settings
) -> None:
    query = "SELECT id, amount, region, big FROM orders WHERE id >= 0"
    connector = create(client, "orders", "database", db_config(query))
    assert connector.status_code == 201

    shown = client.post(f"/api/connectors/{connector.json()['id']}/test").json()
    assert shown["columns"] == ["id", "amount", "region", "big"]
    assert len(shown["rows"]) == 5

    started = fetch(client, settings, connector.json()["id"])
    version = version_of(client, started["dataset_id"])
    assert version["status"] == "ready"
    assert version["rows"] == ORDERS  # three chunks of 1,000
    rows = client.get(
        f"/api/datasets/{started['dataset_id']}/versions/1/rows", params={"limit": 3}
    ).json()
    assert [r[0] for r in rows["rows"]] == [0, 1, 2]  # in the order the query gave them

    run = client.post(
        "/api/runs",
        json={
            "dataset_id": started["dataset_id"],
            "target": "big",
            "model": "decision_tree",
            "features": ["amount", "region"],
        },
    ).json()
    run_jobs(client, settings)
    assert client.get(f"/api/runs/{run['run_id']}").json()["status"] == "succeeded"


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ("DELETE FROM orders", "not_select"),
        ("SELECT 1; DROP TABLE orders", "several_statements"),
        ("WITH x AS (SELECT 1) DELETE FROM orders", "forbidden"),
        ("SELECT * INTO copy FROM orders", "forbidden"),
    ],
)
def test_a_query_that_could_change_data_is_never_saved(
    client: TestClient, query: str, reason: str
) -> None:
    response = create(client, "bad", "database", db_config(query))

    assert response.status_code == 422
    assert response.json()["code"] == "connector.query_not_read_only"
    assert response.json()["params"]["reason"] == reason
    assert client.get("/api/connectors").json()["total"] == 0


def test_a_database_file_must_be_inside_the_allowed_folder(client: TestClient) -> None:
    for database in ("../secret.csv", "../shop.db", "missing.db"):
        response = create(client, "x", "database", db_config("SELECT 1", database))
        assert response.status_code == 422
        assert response.json()["code"] in (
            "connector.path_not_allowed",
            "connector.file_not_found",
            "connector.file_type_not_supported",
        )
    needs_host = create(
        client, "x", "database", {"dialect": "postgresql", "database": "d", "query": "SELECT 1"}
    )
    assert needs_host.json()["code"] == "connector.host_required"


def test_a_query_with_no_rows_fails_the_import_with_a_reason(
    client: TestClient, settings: Settings
) -> None:
    connector_id = create(
        client, "none", "database", db_config("SELECT id FROM orders WHERE id < 0")
    ).json()["id"]

    started = fetch(client, settings, connector_id)

    version = version_of(client, started["dataset_id"])
    assert version["status"] == "failed"
    assert version["error_code"] == "connector.no_rows"


def test_a_postgres_connector_without_its_driver_says_so(client: TestClient) -> None:
    connector = create(
        client,
        "pg",
        "database",
        {
            "dialect": "postgresql",
            "host": "127.0.0.1",
            "port": 9,
            "database": "d",
            "query": "SELECT 1",
        },
        secret={"password": "pw-should-not-leak"},
    )
    assert connector.status_code == 201

    shown = client.post(f"/api/connectors/{connector.json()['id']}/test")

    assert shown.status_code == 422
    assert "pw-should-not-leak" not in shown.text


# ---- a web API -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "pagination"),
    [
        ("/pages", {"type": "page"}),
        ("/offset", {"type": "offset"}),
        ("/cursor", {"type": "cursor", "cursor_path": "meta.next"}),
    ],
)
def test_every_page_of_a_web_api_is_read_and_flattened(
    client: TestClient, settings: Settings, api: Api, path: str, pagination: dict[str, Any]
) -> None:
    connector = create(
        client,
        "api",
        "rest_api",
        rest_config(api, path, **pagination),
        secret={"headers": {"Authorization": TOKEN}},
    )
    assert connector.status_code == 201

    started = fetch(client, settings, connector.json()["id"])

    version = version_of(client, started["dataset_id"])
    assert version["status"] == "ready", version
    assert version["rows"] == ITEMS
    names = {c["name"] for c in version["columns"]}
    assert {"id", "name", "price", "user.city", "user.age", "tags"} <= names
    assert len([r for r in api.requests if r["path"] == path]) == 3  # 10 + 10 + 5
    assert all(r["headers"].get("Authorization") == TOKEN for r in api.requests)
    rows = client.get(
        f"/api/datasets/{started['dataset_id']}/versions/1/rows", params={"limit": 2}
    ).json()
    assert rows["columns"].index("user.city") >= 0
    assert [r[rows["columns"].index("id")] for r in rows["rows"]] == [1, 2]


def test_a_secret_query_parameter_is_sent_and_a_single_object_is_one_record(
    client: TestClient, settings: Settings, api: Api
) -> None:
    connector = create(
        client,
        "keyed",
        "rest_api",
        {"url": f"{api.url}/keyed"},
        secret={"params": {"api_key": KEY}},
    )

    started = fetch(client, settings, connector.json()["id"])

    assert version_of(client, started["dataset_id"])["rows"] == 5
    assert api.requests[-1]["query"]["api_key"] == KEY


def test_the_test_button_shows_a_few_rows_or_the_reason_it_failed(
    client: TestClient, api: Api
) -> None:
    good = create(
        client,
        "good",
        "rest_api",
        rest_config(api, "/pages", type="page"),
        secret={"headers": {"Authorization": TOKEN}},
    ).json()["id"]
    wrong = create(
        client,
        "wrong",
        "rest_api",
        rest_config(api, "/pages", type="page"),
        secret={"headers": {"Authorization": "Bearer nope-nope"}},
    ).json()["id"]

    shown = client.post(f"/api/connectors/{good}/test").json()
    refused = client.post(f"/api/connectors/{wrong}/test")

    assert len(shown["rows"]) == 5 and "user.city" in shown["columns"]
    assert refused.status_code == 422
    assert refused.json() == {"code": "connector.rest_status", "params": {"status": 401}}
    assert client.post("/api/connectors/999/test").status_code == 404


def test_a_web_api_that_fails_fails_the_import_with_a_reason(
    client: TestClient, settings: Settings, api: Api
) -> None:
    api.status = 500
    connector_id = create(
        client,
        "down",
        "rest_api",
        rest_config(api, "/pages", type="page"),
        secret={"headers": {"Authorization": TOKEN}},
    ).json()["id"]

    started = fetch(client, settings, connector_id)

    version = version_of(client, started["dataset_id"])
    assert version["status"] == "failed"
    assert version["error_code"] == "connector.rest_status"


@pytest.mark.parametrize(
    ("config", "code"),
    [
        ({"url": "ftp://example.com/data"}, "connector.url_invalid"),
        ({"url": "https://user:hunter2@example.com/data"}, "connector.url_has_credentials"),
        ({"url": "not a url"}, "connector.url_invalid"),
    ],
)
def test_only_plain_web_addresses_are_accepted(
    client: TestClient, config: dict[str, Any], code: str
) -> None:
    response = create(client, "x", "rest_api", config)

    assert response.status_code == 422
    assert response.json()["code"] == code
    assert "hunter2" not in response.text


def test_a_config_that_does_not_fit_is_refused_with_the_fields_at_fault(
    client: TestClient,
) -> None:
    response = create(client, "x", "database", {"dialect": "oracle", "query": ""})

    assert response.status_code == 422
    assert response.json()["code"] == "connector.invalid"
    fields = {tuple(e["loc"]) for e in response.json()["params"]["errors"]}
    assert ("dialect",) in fields and ("query",) in fields
    assert (
        client.post("/api/connectors", json={"name": "", "kind": "x", "config": {}}).status_code
        == 422
    )


# ---- secrets stay secret ---------------------------------------------------------------------


def everything_said_about(client: TestClient, settings: Settings) -> str:
    """Every response and every record the system keeps, as one text to search."""
    parts = [
        client.get("/api/connectors").text,
        client.get("/api/jobs?limit=200").text,
        client.get("/api/datasets").text,
        client.get("/api/jobs/summary").text,
    ]
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with engine.connect() as connection:
        for table in ("jobs", "dataset_versions", "connectors"):
            parts.append(
                json.dumps([str(r) for r in connection.execute(text(f"SELECT * FROM {table}"))])
            )  # noqa: S608
    return "\n".join(parts)


def test_passwords_and_tokens_are_not_in_responses_logs_or_the_database(
    client: TestClient, settings: Settings, api: Api
) -> None:
    created = create(
        client,
        "careful",
        "rest_api",
        rest_config(api, "/pages", type="page"),
        secret={"headers": {"Authorization": TOKEN}, "params": {"api_key": KEY}},
    )
    connector_id = created.json()["id"]
    fetch(client, settings, connector_id)

    said = everything_said_about(client, settings) + created.text
    assert "TOKEN-9f3a7c21" not in said and KEY not in said
    shown = client.get(f"/api/connectors/{connector_id}").json()
    assert shown["secret_fields"] == ["header:Authorization", "param:api_key"]
    assert "secret" not in shown
    key_file = settings.data_dir / "secret.key"
    assert key_file.is_file() and b"TOKEN" not in key_file.read_bytes()


def test_an_error_that_quotes_the_address_does_not_quote_the_secret(
    client: TestClient, settings: Settings, api: Api
) -> None:
    config = {"url": "http://127.0.0.1:9/pages", "records_path": "data.items"}  # nothing listens
    connector_id = create(
        client, "dead", "rest_api", config, secret={"params": {"api_key": KEY}}
    ).json()["id"]

    started = fetch(client, settings, connector_id)

    version = version_of(client, started["dataset_id"])
    assert version["status"] == "failed"
    assert version["error_code"] in ("connector.rest_unreachable", "connector.rest_timeout")
    assert KEY not in everything_said_about(client, settings)


def test_a_database_password_is_stored_sealed_and_never_returned(
    client: TestClient, settings: Settings
) -> None:
    created = create(
        client,
        "pg",
        "database",
        {"dialect": "postgresql", "host": "db.internal", "database": "d", "query": "SELECT 1"},
        secret={"password": "pg-pass-8812"},
    )

    assert created.status_code == 201
    assert created.json()["secret_fields"] == ["password"]
    assert "pg-pass-8812" not in everything_said_about(client, settings) + created.text


def test_a_changed_key_makes_the_secret_unreadable_instead_of_crashing(
    tmp_path: Path, settings: Settings
) -> None:
    with TestClient(create_app(settings)) as first:
        created = create(
            first,
            "old",
            "rest_api",
            {"url": "http://127.0.0.1:9/x"},
            secret={"headers": {"Authorization": TOKEN}},
        )
        assert created.status_code == 201
    (settings.data_dir / "secret.key").write_bytes(Fernet.generate_key())

    with TestClient(create_app(settings)) as second:
        listed = second.get("/api/connectors")
        assert listed.status_code == 422
        assert listed.json()["code"] == "connector.secret_unreadable"


def test_a_key_from_the_environment_setting_is_used_and_checked(
    tmp_path: Path, settings: Settings
) -> None:
    keyed = Settings.model_validate(
        {**settings.model_dump(), "secret_key": Fernet.generate_key().decode()}
    )
    with TestClient(create_app(keyed)) as client:
        assert (
            create(
                client,
                "k",
                "rest_api",
                {"url": "http://127.0.0.1:9/x"},
                secret={"params": {"a": "bbbb"}},
            ).status_code
            == 201
        )
    assert not (settings.data_dir / "secret.key").exists()

    broken = Settings.model_validate({**settings.model_dump(), "secret_key": "not-a-key"})
    with (
        pytest.raises(Exception, match="connector.secret_key_invalid"),
        TestClient(create_app(broken)),
    ):
        pass


# ---- housekeeping ----------------------------------------------------------------------------


def test_forgetting_a_connector_keeps_the_dataset_it_made(
    client: TestClient, settings: Settings
) -> None:
    connector_id = create(client, "temp", "server_files", {"path": "sensors.csv"}).json()["id"]
    started = fetch(client, settings, connector_id)

    assert client.delete(f"/api/connectors/{connector_id}").status_code == 204

    assert client.get(f"/api/connectors/{connector_id}").status_code == 404
    assert client.delete(f"/api/connectors/{connector_id}").status_code == 404
    assert client.post(f"/api/connectors/{connector_id}/fetch").status_code == 404
    assert version_of(client, started["dataset_id"])["status"] == "ready"
