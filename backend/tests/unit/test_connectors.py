import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import text

from mltp.connectors.crypto import SecretBox, SecretError, redact, secret_values
from mltp.connectors.errors import ConnectorError
from mltp.connectors.files import TABLE_SUFFIXES, list_files, resolve_inside
from mltp.connectors.rest import RestConfig, check_url, dig, flatten, iter_pages, records_of
from mltp.connectors.sql import DatabaseConfig, check_select, open_readonly

# ---- only a read-only SELECT may run ---------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM orders",
        "select a, b from t where c > 3;",
        "  WITH x AS (SELECT 1 AS n) SELECT n FROM x  ",
        "SELECT updated_at, created_by FROM t",  # a longer word is not a statement
        "SELECT 'drop table x; delete from y' AS note FROM t",  # text inside quotes is only text
        'SELECT "delete" FROM t',  # so is a quoted column name
        "SELECT replace(name, 'a', 'b') FROM t",
        "SELECT a -- insert into x\nFROM t",  # and a comment
        "SELECT /* drop table t */ a FROM t",
    ],
)
def test_a_plain_select_is_accepted(query: str) -> None:
    assert check_select(query).lower().startswith(("select", "with"))


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ("SELECT 1; DROP TABLE t", "several_statements"),
        ("SELECT 1;\nDELETE FROM t", "several_statements"),
        ("DELETE FROM t", "not_select"),
        ("insert into t values (1)", "not_select"),
        ("UPDATE t SET a = 1", "not_select"),
        ("PRAGMA writable_schema = 1", "not_select"),
        ("EXEC sp_who", "not_select"),
        ("  ", "not_select"),
        ("WITH x AS (SELECT 1) DELETE FROM t", "forbidden"),
        ("WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x", "forbidden"),
        ("SELECT * INTO copy_of_t FROM t", "forbidden"),
        ("SELECT * FROM t; -- harmless\nDROP TABLE t", "several_statements"),
        ("SELECT 1 /* x */; DROP TABLE t", "several_statements"),
        ("SELECT a FROM t WHERE x = 'it''s'; DROP TABLE t", "several_statements"),
    ],
)
def test_anything_that_could_change_data_is_refused(query: str, reason: str) -> None:
    with pytest.raises(ConnectorError) as caught:
        check_select(query)

    assert caught.value.code == "connector.query_not_read_only"
    assert caught.value.params["reason"] == reason


def test_a_sqlite_file_is_opened_so_that_it_cannot_be_written(tmp_path: Path) -> None:
    root = tmp_path / "files"
    root.mkdir()
    con = sqlite3.connect(root / "shop.db")
    con.execute("CREATE TABLE t (a INTEGER)")
    con.execute("INSERT INTO t VALUES (1)")
    con.commit()
    con.close()
    config = DatabaseConfig(dialect="sqlite", database="shop.db", query="SELECT a FROM t")

    with open_readonly(config, None, [root], 5) as connection:
        assert connection.execute(text("SELECT a FROM t")).scalar_one() == 1
        with pytest.raises(Exception, match="readonly"):
            connection.execute(text("INSERT INTO t VALUES (2)"))


# ---- files only inside the allowed folders ---------------------------------------------------


@pytest.fixture
def roots(tmp_path: Path) -> list[Path]:
    allowed = tmp_path / "allowed"
    (allowed / "sub").mkdir(parents=True)
    (allowed / "data.csv").write_text("a\n1\n")
    (allowed / "sub" / "deep.csv").write_text("a\n1\n")
    (allowed / "notes.exe").write_text("x")
    (tmp_path / "outside.csv").write_text("a\n1\n")
    (tmp_path / "allowed-but-not").mkdir()
    (tmp_path / "allowed-but-not" / "sibling.csv").write_text("a\n1\n")
    return [allowed]


def test_a_file_inside_the_folder_is_found(roots: list[Path]) -> None:
    assert resolve_inside(roots, 0, "data.csv", TABLE_SUFFIXES) == roots[0] / "data.csv"
    assert resolve_inside(roots, 0, "sub/deep.csv", TABLE_SUFFIXES).name == "deep.csv"
    assert resolve_inside(roots, 0, "sub/../data.csv", TABLE_SUFFIXES).name == "data.csv"


@pytest.mark.parametrize(
    "relative",
    [
        "../outside.csv",
        "sub/../../outside.csv",
        "../allowed-but-not/sibling.csv",  # a folder whose name starts the same way
        "..\\outside.csv",
        "/etc/passwd.csv",
        "C:\\Windows\\win.csv",
        "C:/outside.csv",
        "\\\\server\\share\\x.csv",
        "",
        "data.csv\x00.exe",
    ],
)
def test_no_spelling_of_a_path_gets_out_of_the_folder(roots: list[Path], relative: str) -> None:
    with pytest.raises(ConnectorError) as caught:
        resolve_inside(roots, 0, relative, TABLE_SUFFIXES)

    assert caught.value.code == "connector.path_not_allowed"


def test_other_kinds_of_file_and_missing_files_are_refused_by_name(roots: list[Path]) -> None:
    with pytest.raises(ConnectorError) as kind:
        resolve_inside(roots, 0, "notes.exe", TABLE_SUFFIXES)
    with pytest.raises(ConnectorError) as missing:
        resolve_inside(roots, 0, "nothing.csv", TABLE_SUFFIXES)
    with pytest.raises(ConnectorError) as folder:
        resolve_inside(roots, 5, "data.csv", TABLE_SUFFIXES)

    assert kind.value.code == "connector.file_type_not_supported"
    assert missing.value.code == "connector.file_not_found"
    assert folder.value.code == "connector.path_not_allowed"


def test_a_link_that_points_outside_is_not_followed(roots: list[Path], tmp_path: Path) -> None:
    link = roots[0] / "link.csv"
    try:
        link.symlink_to(tmp_path / "outside.csv")
    except OSError:
        pytest.skip("this system does not allow links without extra rights")

    with pytest.raises(ConnectorError) as caught:
        resolve_inside(roots, 0, "link.csv", TABLE_SUFFIXES)
    assert caught.value.code == "connector.path_not_allowed"
    assert "link.csv" not in {f["path"] for f in list_files(roots)}


def test_the_list_holds_only_supported_files_inside_the_folder(roots: list[Path]) -> None:
    found = {(f["root"], f["path"]) for f in list_files(roots)}

    assert found == {(0, "data.csv"), (0, "sub/deep.csv")}


# ---- secrets ---------------------------------------------------------------------------------


def test_a_secret_is_sealed_and_only_the_same_key_opens_it() -> None:
    from cryptography.fernet import Fernet

    box = SecretBox(Fernet.generate_key())
    token = box.seal({"password": "hunter2-hunter2"})

    assert "hunter2" not in token
    assert box.open(token) == {"password": "hunter2-hunter2"}
    assert box.open(None) == {}
    with pytest.raises(SecretError) as caught:
        SecretBox(Fernet.generate_key()).open(token)
    assert caught.value.code == "connector.secret_unreadable"
    with pytest.raises(SecretError) as bad:
        SecretBox(b"not a key")
    assert bad.value.code == "connector.secret_key_invalid"


def test_an_empty_secret_key_setting_falls_back_to_the_key_file(tmp_path: Path) -> None:
    # docker compose passes MLTP_SECRET_KEY="" when the variable is unset
    from pydantic import SecretStr

    from mltp.connectors.crypto import load_box
    from mltp.settings import Settings

    settings = Settings(data_dir=tmp_path, secret_key=SecretStr(""))

    token = load_box(settings).seal({"password": "abcdef"})

    assert (tmp_path / "secret.key").is_file()
    assert load_box(settings).open(token) == {"password": "abcdef"}


def test_every_secret_value_is_blanked_out_of_a_message() -> None:
    secret = {"password": "s3cret-pass", "headers": {"Authorization": "Bearer TOKEN-ABC"}, "n": 5}

    message = redact("could not reach http://x/?key=s3cret-pass with Bearer TOKEN-ABC", secret)

    assert "s3cret-pass" not in message and "TOKEN-ABC" not in message
    assert message.count("***") == 2
    assert secret_values({"short": "ab", "long": "abcd"}) == ["abcd"]  # "ab" would blank words
    assert redact("a long secret and the secret", {"x": "secret", "y": "a long secret"}) == (
        "*** and the ***"
    )


# ---- reading a web API -----------------------------------------------------------------------


def test_nested_records_become_dotted_columns_and_lists_become_text() -> None:
    frame = flatten(
        [
            {"id": 1, "user": {"name": "a", "geo": {"city": "x"}}, "tags": ["p", "q"]},
            {"id": 2, "user": {"name": "b", "geo": {"city": "y"}}, "tags": []},
        ]
    )

    assert list(frame.columns) == ["id", "tags", "user.name", "user.geo.city"]
    assert frame["user.geo.city"].tolist() == ["x", "y"]
    assert frame["tags"].tolist() == ['["p", "q"]', "[]"]


def test_records_are_found_by_a_dotted_path() -> None:
    body = {"data": {"items": [{"a": 1}]}, "list": [{"a": 2}]}

    assert dig(body, "data.items") == [{"a": 1}]
    assert dig(body, "list.0.a") == 2
    assert dig(body, "data.nope") is None
    assert records_of(body, "data.items") == [{"a": 1}]
    assert records_of({"a": 1}, None) == [{"a": 1}]  # one object is one record
    with pytest.raises(ConnectorError) as caught:
        records_of(body, "data.nope")
    assert caught.value.code == "connector.rest_no_records"
    with pytest.raises(ConnectorError) as scalars:
        records_of({"x": [1, 2]}, "x")
    assert scalars.value.code == "connector.rest_not_objects"


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("ftp://example.com/x", "connector.url_invalid"),
        ("file:///etc/passwd", "connector.url_invalid"),
        ("example.com/x", "connector.url_invalid"),
        ("https://user:pw@example.com/x", "connector.url_has_credentials"),
    ],
)
def test_only_web_addresses_without_a_password_are_accepted(url: str, code: str) -> None:
    with pytest.raises(ConnectorError) as caught:
        check_url(url)

    assert caught.value.code == code
    check_url("https://example.com/x?y=1")


def test_a_page_limit_stops_an_api_that_never_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    import mltp.connectors.rest as module

    calls: list[dict[str, str]] = []

    def endless(
        _client: object, _url: str, params: dict[str, str]
    ) -> dict[str, list[dict[str, int]]]:
        calls.append(params)
        return {"items": [{"a": 1}]}

    monkeypatch.setattr(module, "_get", endless)
    config = RestConfig.model_validate(
        {
            "url": "http://example.com/x",
            "records_path": "items",
            "pagination": {"type": "page", "max_pages": 7},
        }
    )

    pages = list(iter_pages(config, {}, {}, 5))

    assert len(pages) == 7
    assert [c["page"] for c in calls] == ["1", "2", "3", "4", "5", "6", "7"]
