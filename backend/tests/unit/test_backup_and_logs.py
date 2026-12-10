import json
import logging
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from mltp.core.logs import JsonFormatter
from mltp.housekeeping.backup import backup_database


def make_db(path: Path, rows: int = 100) -> None:
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE t (n INTEGER)")
    con.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(rows)])
    con.commit()
    con.close()


def count(path: Path) -> int:
    con = sqlite3.connect(path)
    try:
        return int(con.execute("SELECT count(*) FROM t").fetchone()[0])
    finally:
        con.close()


def test_a_backup_is_a_complete_copy_that_opens_on_its_own(tmp_path: Path) -> None:
    source = tmp_path / "metadata.db"
    make_db(source)

    copy = backup_database(source, tmp_path / "backups")

    assert copy.name.startswith("metadata-") and copy.suffix == ".db"
    assert count(copy) == 100


def test_a_backup_taken_while_another_process_writes_is_consistent(tmp_path: Path) -> None:
    source = tmp_path / "metadata.db"
    make_db(source, 10)
    stop = threading.Event()

    def writer() -> None:
        con = sqlite3.connect(source, timeout=30)
        n = 10
        while not stop.is_set():
            con.execute("INSERT INTO t VALUES (?)", (n,))
            con.commit()
            n += 1
        con.close()

    thread = threading.Thread(target=writer)
    thread.start()
    try:
        copies = [
            backup_database(source, tmp_path / "b", keep=50, now=datetime(2026, 1, 1, 0, 0, i))
            for i in range(5)
        ]
    finally:
        stop.set()
        thread.join()

    for copy in copies:
        check = sqlite3.connect(copy)
        assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        check.close()
        assert count(copy) >= 10


def test_only_the_newest_copies_are_kept(tmp_path: Path) -> None:
    source = tmp_path / "metadata.db"
    make_db(source, 3)
    start = datetime(2026, 1, 1, 12, 0, 0)

    for i in range(6):
        backup_database(source, tmp_path / "b", keep=3, now=start + timedelta(seconds=i))

    names = sorted(p.name for p in (tmp_path / "b").glob("metadata-*.db"))
    assert names == [
        "metadata-20260101-120003.db",
        "metadata-20260101-120004.db",
        "metadata-20260101-120005.db",
    ]


def test_a_log_line_is_one_json_object_with_the_text_of_the_message() -> None:
    record = logging.LogRecord("mltp.test", logging.WARNING, __file__, 1, "ไฟล์ %s", ("a",), None)
    record.user = "somchai"

    entry = json.loads(JsonFormatter().format(record))

    assert entry["level"] == "WARNING" and entry["logger"] == "mltp.test"
    assert entry["message"] == "ไฟล์ a" and entry["user"] == "somchai"
    assert entry["time"].endswith("+00:00")


def test_an_exception_is_kept_inside_the_same_line() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())

    text = JsonFormatter().format(record)

    assert "\n" not in text
    assert "ValueError: boom" in json.loads(text)["exception"]
