import io
import stat
import zipfile
from pathlib import Path

import pytest

from mltp.vision.archive import (
    EntryUnreadable,
    LimitState,
    is_unsafe,
    list_entries,
    open_archive,
    write_entry,
)
from mltp.vision.errors import ArchiveError


def make_zip(path: Path, entries: dict[str, bytes], compression=zipfile.ZIP_STORED) -> Path:
    with zipfile.ZipFile(path, "w", compression) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return path


def test_not_a_zip(tmp_path):
    bad = tmp_path / "x.zip"
    bad.write_bytes(b"this is not a zip file at all")
    with pytest.raises(ArchiveError) as err:
        open_archive(bad, max_files=10)
    assert err.value.code == "image.archive_invalid"


def test_truncated_zip(tmp_path):
    good = make_zip(tmp_path / "g.zip", {"a.jpg": b"x" * 100})
    cut = tmp_path / "cut.zip"
    cut.write_bytes(good.read_bytes()[:-30])
    with pytest.raises(ArchiveError) as err:
        open_archive(cut, max_files=10)
    assert err.value.code == "image.archive_invalid"


def test_encrypted_zip(tmp_path):
    good = make_zip(tmp_path / "g.zip", {"a.jpg": b"x" * 10})
    raw = bytearray(good.read_bytes())
    i = raw.index(b"PK\x01\x02")
    raw[i + 8] |= 0x1  # general purpose flag bit 0 in the central directory
    enc = tmp_path / "enc.zip"
    enc.write_bytes(bytes(raw))
    with pytest.raises(ArchiveError) as err:
        open_archive(enc, max_files=10)
    assert err.value.code == "image.archive_invalid"


def test_too_many_files(tmp_path):
    z = make_zip(tmp_path / "m.zip", {f"{i}.jpg": b"x" for i in range(5)})
    with pytest.raises(ArchiveError) as err:
        open_archive(z, max_files=4)
    assert err.value.code == "image.too_many_files"
    open_archive(z, max_files=5).close()


def test_declared_size_over_limit_is_refused_before_writing(tmp_path):
    z = make_zip(tmp_path / "b.zip", {"a.jpg": bytes(3_000_000)}, zipfile.ZIP_DEFLATED)
    dest = tmp_path / "out"
    with open_archive(z, max_files=10) as zf:
        (entry,) = list_entries(zf)[0]
        with pytest.raises(ArchiveError) as err:
            write_entry(zf, entry.info, dest, "0.jpg", LimitState(1_000_000))
    assert err.value.code == "image.too_large_uncompressed"
    assert not (dest / "0.jpg").exists()


class _LyingZip:
    """Declares 10 bytes but streams 3 MiB, like a hostile archive would."""

    def open(self, info, mode="r"):
        return io.BytesIO(bytes(3 * 1024 * 1024))


def test_real_bytes_are_counted_not_declared(tmp_path):
    info = zipfile.ZipInfo("a.jpg")
    info.file_size = 10
    dest = tmp_path / "out"
    with pytest.raises(ArchiveError) as err:
        write_entry(_LyingZip(), info, dest, "0.jpg", LimitState(1024 * 1024))
    assert err.value.code == "image.too_large_uncompressed"
    assert not (dest / "0.jpg").exists()


def test_total_is_cumulative(tmp_path):
    z = make_zip(tmp_path / "t.zip", {"a.jpg": b"x" * 600, "b.jpg": b"y" * 600})
    limit = LimitState(1000)
    with open_archive(z, max_files=10) as zf:
        entries, _ = list_entries(zf)
        assert write_entry(zf, entries[0].info, tmp_path / "o", "0.jpg", limit) == 600
        with pytest.raises(ArchiveError):
            write_entry(zf, entries[1].info, tmp_path / "o", "1.jpg", limit)


def test_unsafe_names_and_symlinks_are_skipped(tmp_path):
    z = tmp_path / "u.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("ok/a.jpg", b"1")
        zf.writestr("../evil.jpg", b"2")
        zf.writestr("/abs.jpg", b"3")
        zf.writestr("C:/x.jpg", b"4")
        zf.writestr("a/../../x.jpg", b"5")
        zf.writestr("dir/", b"")
        link = zipfile.ZipInfo("link.jpg")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(link, b"target")
    with open_archive(z, max_files=20) as zf:
        entries, skipped = list_entries(zf)
    assert [e.name for e in entries] == ["ok/a.jpg"]
    assert skipped["unsafe_path"] == 5


def test_nul_and_backslash_names():
    nul = zipfile.ZipInfo("a.jpg")
    nul.orig_filename = "a\x00.jpg"
    assert is_unsafe(nul)
    back = zipfile.ZipInfo("x.jpg")
    back.orig_filename = "..\\x.jpg"
    assert is_unsafe(back)
    back.orig_filename = "\\x.jpg"
    assert is_unsafe(back)


def test_write_entry_uses_given_name_only(tmp_path):
    z = make_zip(tmp_path / "w.zip", {"weird name ไทย.jpg": b"data"})
    dest = tmp_path / "out"
    with open_archive(z, max_files=10) as zf:
        (entry,) = list_entries(zf)[0]
        write_entry(zf, entry.info, dest, "3/1.jpg", LimitState(100))
    assert [p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()] == ["3/1.jpg"]
    assert (dest / "3" / "1.jpg").read_bytes() == b"data"


@pytest.mark.parametrize("bad", ["../x.jpg", "/x.jpg", "a/../../x.jpg", ""])
def test_write_entry_rejects_stored_names_outside(tmp_path, bad):
    z = make_zip(tmp_path / "w.zip", {"a.jpg": b"data"})
    with open_archive(z, max_files=10) as zf:
        (entry,) = list_entries(zf)[0]
        with pytest.raises(ValueError):
            write_entry(zf, entry.info, tmp_path / "out", bad, LimitState(100))
    assert not (tmp_path / "x.jpg").exists()


def test_corrupt_entry_is_reported_and_removed(tmp_path):
    z = make_zip(tmp_path / "c.zip", {"a.jpg": b"abcdefgh" * 100}, zipfile.ZIP_DEFLATED)
    raw = bytearray(z.read_bytes())
    raw[40] ^= 0xFF  # inside the compressed data of the first entry
    z.write_bytes(bytes(raw))
    dest = tmp_path / "out"
    with open_archive(z, max_files=10) as zf:
        (entry,) = list_entries(zf)[0]
        with pytest.raises(EntryUnreadable):
            write_entry(zf, entry.info, dest, "0.jpg", LimitState(10_000))
    assert not (dest / "0.jpg").exists()
