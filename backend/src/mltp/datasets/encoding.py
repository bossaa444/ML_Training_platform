"""Find a CSV's text encoding and rewrite it as UTF-8.

DuckDB reads UTF-8 (and, natively, UTF-16 and Latin-1). Thai Windows files (cp874) and Chinese
files (GB18030) need a DuckDB extension that is downloaded from the internet, which a factory
server may not have, so those are converted here in bounded memory, one chunk at a time.
"""

import codecs
from collections.abc import Callable
from pathlib import Path

SAMPLE_BYTES = 4 * 1024 * 1024

# What a user may pick in the upload form. "auto" runs detect_encoding().
CHOICES = ("auto", "utf-8", "cp874", "gb18030", "latin-1", "utf-16")

# DuckDB handles these itself; everything else is converted first.
DUCKDB_NATIVE = frozenset({"utf-8", "utf-8-sig"})


def _decodes_cleanly(sample: bytes, encoding: str) -> bool:
    decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
    try:
        # final=False: the sample may end in the middle of a multi-byte character.
        decoder.decode(sample, final=False)
    except UnicodeDecodeError:
        return False
    return True


def detect_encoding(sample: bytes) -> str:
    """Best guess for the encoding of ``sample`` (the start of a file).

    A BOM decides it. Otherwise valid UTF-8 wins. Failing that, Thai (cp874) and Chinese
    (GB18030) are told apart by which one decodes without error: Thai text read as GB18030
    breaks on the first odd run of high bytes before a space or comma, and Chinese text read as
    cp874 hits one of cp874's unassigned bytes. If both survive (a very short sample) Thai wins,
    which is why the upload form lets the user pick an encoding explicitly.
    """
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    if _decodes_cleanly(sample, "utf-8"):
        return "utf-8"
    thai = _decodes_cleanly(sample, "cp874")
    chinese = _decodes_cleanly(sample, "gb18030")
    if chinese and not thai:
        return "gb18030"
    if thai:
        return "cp874"
    return "latin-1"  # decodes any byte, so it never fails


def read_sample(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(SAMPLE_BYTES)


def resolve_encoding(path: Path, choice: str) -> str:
    return detect_encoding(read_sample(path)) if choice == "auto" else choice


def transcode_to_utf8(
    source: Path,
    destination: Path,
    encoding: str,
    progress: Callable[[int, int], None] | None = None,
    chunk_bytes: int = 1 << 20,
) -> int:
    """Rewrite ``source`` as UTF-8 and return how many characters could not be decoded.

    Bytes the encoding cannot represent become U+FFFD rather than aborting a multi-gigabyte
    import; the count lets the caller warn the user. Newlines are copied untouched.
    """
    decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
    total = source.stat().st_size
    done = 0
    replaced = 0
    with source.open("rb") as reader, destination.open("w", encoding="utf-8", newline="") as writer:
        while block := reader.read(chunk_bytes):
            text = decoder.decode(block)
            replaced += text.count("\ufffd")
            writer.write(text)
            done += len(block)
            if progress:
                progress(done, total)
        tail = decoder.decode(b"", final=True)
        replaced += tail.count("\ufffd")
        writer.write(tail)
    return replaced
