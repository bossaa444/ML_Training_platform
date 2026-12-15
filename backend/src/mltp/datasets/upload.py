"""Receive an uploaded file without ever holding it in memory."""

import asyncio
import codecs
import re
from collections.abc import AsyncIterator
from pathlib import Path

SNIFF_BYTES = 8192
FLUSH_BYTES = 1 << 20

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class UploadError(Exception):
    def __init__(
        self, status_code: int, code: str, params: dict[str, object] | None = None
    ) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.params = params or {}


def clean_filename(raw: str) -> str:
    """The name to show the user: no folders, no control characters, at most 255 characters.

    The name is only ever displayed; the file on disk gets a generated name.
    """
    name = _CONTROL.sub("", raw.replace("\\", "/").rsplit("/", 1)[-1]).strip()
    return name[:255]


def dataset_name(filename: str) -> str:
    stem = filename.rsplit(".", 1)[0].strip()
    return stem or "dataset"


def is_csv_name(filename: str) -> bool:
    return filename.lower().endswith(".csv")


def _check_is_text(head: bytes) -> None:
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return  # UTF-16 text legitimately contains NUL bytes
    if b"\x00" in head:
        raise UploadError(415, "dataset.not_text")


async def save_stream(
    chunks: AsyncIterator[bytes],
    destination: Path,
    max_bytes: int,
    flush_bytes: int = FLUSH_BYTES,
    *,
    expect_text: bool = True,
) -> int:
    """Write ``chunks`` to ``destination`` and return the byte count.

    Memory stays at about ``flush_bytes`` however large the file is. The upload is refused as
    soon as it passes ``max_bytes`` or its first bytes look binary, and a partial file is never
    left behind.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    head = b""
    head_checked = False
    buffer = bytearray()
    try:
        with destination.open("wb") as handle:
            async for chunk in chunks:
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise UploadError(413, "dataset.too_large", {"limit_bytes": max_bytes})
                if expect_text and not head_checked:
                    head += chunk
                    if len(head) >= SNIFF_BYTES:
                        _check_is_text(head[:SNIFF_BYTES])
                        head_checked = True
                        head = b""
                buffer += chunk
                if len(buffer) >= flush_bytes:
                    block = bytes(buffer)
                    buffer.clear()
                    await asyncio.to_thread(handle.write, block)
            if buffer:
                await asyncio.to_thread(handle.write, bytes(buffer))
        if total == 0:
            raise UploadError(422, "dataset.empty")
        if expect_text and not head_checked:
            _check_is_text(head)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return total
