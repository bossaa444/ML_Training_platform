import tracemalloc
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from mltp.datasets.upload import (
    UploadError,
    clean_filename,
    dataset_name,
    is_csv_name,
    save_stream,
)

# anyio (installed with FastAPI) runs the async tests; asyncio is the only backend we use.
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def chunks(*parts: bytes) -> AsyncIterator[bytes]:
    for part in parts:
        yield part


async def test_writes_the_whole_stream(tmp_path: Path) -> None:
    dest = tmp_path / "up" / "a.csv"

    size = await save_stream(chunks(b"a,b\n", b"1,2\n", b"3,4\n"), dest, max_bytes=1000)

    assert size == 12
    assert dest.read_bytes() == b"a,b\n1,2\n3,4\n"


async def test_refuses_an_empty_upload_and_leaves_nothing(tmp_path: Path) -> None:
    dest = tmp_path / "a.csv"

    with pytest.raises(UploadError) as caught:
        await save_stream(chunks(), dest, max_bytes=1000)

    assert (caught.value.status_code, caught.value.code) == (422, "dataset.empty")
    assert not dest.exists()


async def test_refuses_a_file_over_the_limit_and_removes_the_partial(tmp_path: Path) -> None:
    dest = tmp_path / "a.csv"

    with pytest.raises(UploadError) as caught:
        await save_stream(chunks(b"x" * 600, b"y" * 600), dest, max_bytes=1000, flush_bytes=100)

    assert (caught.value.status_code, caught.value.code) == (413, "dataset.too_large")
    assert caught.value.params == {"limit_bytes": 1000}
    assert not dest.exists()


async def test_the_limit_is_inclusive(tmp_path: Path) -> None:
    assert await save_stream(chunks(b"x" * 1000), tmp_path / "a.csv", max_bytes=1000) == 1000


async def test_refuses_binary_content(tmp_path: Path) -> None:
    dest = tmp_path / "a.csv"

    with pytest.raises(UploadError) as caught:
        await save_stream(chunks(b"PK\x03\x04\x00\x00binary"), dest, max_bytes=1000)

    assert (caught.value.status_code, caught.value.code) == (415, "dataset.not_text")
    assert not dest.exists()


async def test_binary_after_the_sniffed_start_is_not_checked_but_a_long_binary_head_is(
    tmp_path: Path,
) -> None:
    head = b"a,b\n" + b"1,2\n" * 3000  # more than 8 KB of text first
    await save_stream(chunks(head, b"\x00\x00"), tmp_path / "ok.csv", max_bytes=10**6)

    with pytest.raises(UploadError):
        await save_stream(chunks(b"\x00" * 9000), tmp_path / "bad.csv", max_bytes=10**6)


async def test_utf16_text_is_allowed_despite_its_nul_bytes(tmp_path: Path) -> None:
    data = "a,b\n1,2\n".encode("utf-16")

    assert await save_stream(chunks(data), tmp_path / "a.csv", max_bytes=1000) == len(data)


async def test_a_stream_that_fails_midway_leaves_no_partial_file(tmp_path: Path) -> None:
    async def broken() -> AsyncIterator[bytes]:
        yield b"a,b\n"
        raise ConnectionError("client went away")

    dest = tmp_path / "a.csv"
    with pytest.raises(ConnectionError):
        await save_stream(broken(), dest, max_bytes=1000)

    assert not dest.exists()


async def test_memory_stays_flat_while_receiving_a_large_file(tmp_path: Path) -> None:
    """200 MB streamed in 64 KB pieces must not be held in memory."""
    piece = (b"1234567,some,text,here,0.5\n" * 2400)[: 64 * 1024]
    count = 3200  # 3200 x 64 KB = 200 MB

    async def big() -> AsyncIterator[bytes]:
        yield b"a,b,c,d,e\n"
        for _ in range(count):
            yield piece

    tracemalloc.start()
    try:
        size = await save_stream(big(), tmp_path / "big.csv", max_bytes=10**10)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert size == 10 + count * len(piece)
    assert (tmp_path / "big.csv").stat().st_size == size
    assert peak < 16 * 1024 * 1024, f"peak {peak / 1e6:.1f} MB while receiving 200 MB"


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("data.csv", "data.csv"),
        ("C:\\Users\\x\\data.csv", "data.csv"),
        ("../../etc/passwd.csv", "passwd.csv"),
        ("a\x00b\x1f.csv", "ab.csv"),
        ("  spaced.csv  ", "spaced.csv"),
        ("ข้อมูล.csv", "ข้อมูล.csv"),
    ],
)
def test_clean_filename(raw: str, clean: str) -> None:
    assert clean_filename(raw) == clean


def test_clean_filename_limits_length() -> None:
    assert len(clean_filename("x" * 500 + ".csv")) == 255


def test_names() -> None:
    assert dataset_name("weld results.csv") == "weld results"
    assert dataset_name("a.b.csv") == "a.b"
    assert dataset_name(".csv") == "dataset"
    assert is_csv_name("A.CSV")
    assert not is_csv_name("a.csv.exe")
    assert not is_csv_name("a.xlsx")
