"""Read a zip without trusting it: no extractall, our own file names, real byte counting."""

import re
import stat
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol

from mltp.vision.errors import ArchiveError

CHUNK_BYTES = 1024 * 1024
SKIP_UNSAFE_PATH = "unsafe_path"

_DRIVE = re.compile(r"^[A-Za-z]:")


class EntryUnreadable(Exception):
    """One entry cannot be read (corrupt data or unsupported compression)."""


@dataclass(frozen=True)
class ArchiveEntry:
    info: zipfile.ZipInfo
    name: str  # safe path inside the archive, with '/' separators


class _Opener(Protocol):
    def open(self, name: zipfile.ZipInfo, mode: str = "r") -> BinaryIO: ...


class LimitState:
    """Running total of bytes actually written, shared by every ``write_entry`` call."""

    def __init__(self, max_uncompressed: int) -> None:
        self.max_uncompressed = max_uncompressed
        self.used = 0

    def add(self, size: int) -> None:
        self.used += size
        if self.used > self.max_uncompressed:
            raise ArchiveError("image.too_large_uncompressed")


def open_archive(path: Path, *, max_files: int) -> zipfile.ZipFile:
    """Open ``path`` and check the entry count and encryption. The caller closes it."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, EOFError, zlib.error, NotImplementedError) as exc:
        raise ArchiveError("image.archive_invalid") from exc
    try:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise ArchiveError("image.too_many_files", {"max": max_files})
        if any(i.flag_bits & 0x1 for i in infos):
            raise ArchiveError("image.archive_invalid")
    except BaseException:
        zf.close()
        raise
    return zf


def is_unsafe(info: zipfile.ZipInfo) -> bool:
    """True when the entry name could escape the destination or the entry is a symlink."""
    name = info.orig_filename
    if "\x00" in name or name.startswith(("/", "\\")) or _DRIVE.match(name):
        return True
    if ".." in name.replace("\\", "/").split("/"):
        return True
    return stat.S_ISLNK(info.external_attr >> 16)


def _is_dir(info: zipfile.ZipInfo) -> bool:
    return info.is_dir() or info.orig_filename.endswith("\\")


def list_entries(zf: zipfile.ZipFile) -> tuple[list[ArchiveEntry], Counter[str]]:
    """File entries that are safe to read, plus a count of the unsafe ones skipped.

    Directories are not files and are not counted.
    """
    entries: list[ArchiveEntry] = []
    skipped: Counter[str] = Counter()
    for info in zf.infolist():
        if _is_dir(info):
            continue
        if is_unsafe(info):
            skipped[SKIP_UNSAFE_PATH] += 1
            continue
        entries.append(ArchiveEntry(info, info.orig_filename.replace("\\", "/")))
    return entries, skipped


def write_entry(
    zf: _Opener,
    info: zipfile.ZipInfo,
    dest_dir: Path,
    stored_name: str,
    limit: LimitState,
) -> int:
    """Copy one entry to ``dest_dir / stored_name`` and return the bytes written.

    ``stored_name`` is chosen by the caller (for example ``3/17.jpg``), never taken from the
    archive. Bytes are counted as they are read; the declared size is not trusted. A partial
    file is removed when this fails.
    """
    rel = PurePosixPath(stored_name.replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or "\x00" in stored_name:
        raise ValueError(f"bad stored name: {stored_name!r}")
    root = dest_dir.resolve()
    target = (root / Path(*rel.parts)).resolve()
    if root != target and root not in target.parents:
        raise ValueError(f"stored name leaves destination: {stored_name!r}")
    if limit.used + info.file_size > limit.max_uncompressed:
        raise ArchiveError("image.too_large_uncompressed")
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with zf.open(info) as src, target.open("xb") as out:
            while chunk := src.read(CHUNK_BYTES):
                limit.add(len(chunk))
                written += len(chunk)
                out.write(chunk)
    except (zipfile.BadZipFile, EOFError, zlib.error, NotImplementedError, RuntimeError) as exc:
        limit.used -= written
        target.unlink(missing_ok=True)
        raise EntryUnreadable(str(exc)) from exc
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return written
