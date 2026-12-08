import codecs
from pathlib import Path

import pytest

from mltp.datasets.encoding import detect_encoding, resolve_encoding, transcode_to_utf8

THAI = "ชื่อ,อายุ,เมือง\nสมชาย,30,กรุงเทพ\nสมหญิง,25,เชียงใหม่\nวิชัย,41,ขอนแก่น\n" * 20
CHINESE = "姓名,年龄,城市\n张三,30,北京\n李四,25,上海\n王五,41,广州\n赵六,38,深圳\n" * 20


def test_ascii_is_utf8() -> None:
    assert detect_encoding(b"a,b\n1,2\n") == "utf-8"


def test_utf8_with_thai_text() -> None:
    assert detect_encoding(THAI.encode("utf-8")) == "utf-8"


def test_boms_are_recognised() -> None:
    assert detect_encoding(codecs.BOM_UTF8 + b"a,b\n") == "utf-8-sig"
    assert detect_encoding("a,b\n".encode("utf-16")) == "utf-16"  # includes a BOM
    assert detect_encoding(codecs.BOM_UTF16_BE + "a".encode("utf-16-be")) == "utf-16"


def test_thai_windows_file_is_cp874() -> None:
    assert detect_encoding(THAI.encode("cp874")) == "cp874"


def test_chinese_file_is_gb18030() -> None:
    assert detect_encoding(CHINESE.encode("gb18030")) == "gb18030"


def test_a_sample_cut_in_the_middle_of_a_character_still_detects() -> None:
    data = THAI.encode("utf-8")
    assert detect_encoding(data[:-1]) == "utf-8"  # last character is incomplete
    data = CHINESE.encode("gb18030")
    assert detect_encoding(data[:-1]) == "gb18030"


def test_bytes_that_fit_nothing_fall_back_to_latin1() -> None:
    # 0x81 is undefined in cp874 and an incomplete pair in gb18030; 0xff breaks utf-8.
    assert detect_encoding(b"a,b\n\x81\xff,2\n") == "latin-1"


def test_resolve_uses_the_user_choice_over_detection(tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    path.write_bytes(CHINESE.encode("gb18030"))

    assert resolve_encoding(path, "auto") == "gb18030"
    assert resolve_encoding(path, "cp874") == "cp874"


@pytest.mark.parametrize(
    ("text", "encoding"),
    [(THAI, "cp874"), (CHINESE, "gb18030"), (THAI, "utf-16"), ("é,ü\n1,2\n", "latin-1")],
)
def test_transcode_round_trips(tmp_path: Path, text: str, encoding: str) -> None:
    source = tmp_path / "in.csv"
    out = tmp_path / "out.csv"
    source.write_bytes(text.encode(encoding))

    replaced = transcode_to_utf8(source, out, encoding)

    assert replaced == 0
    assert out.read_text(encoding="utf-8") == text


def test_transcode_survives_characters_split_across_chunks(tmp_path: Path) -> None:
    source = tmp_path / "in.csv"
    out = tmp_path / "out.csv"
    source.write_bytes(CHINESE.encode("gb18030"))

    transcode_to_utf8(source, out, "gb18030", chunk_bytes=3)  # 2-byte chars straddle chunks

    assert out.read_text(encoding="utf-8") == CHINESE


def test_transcode_keeps_newlines_exactly(tmp_path: Path) -> None:
    source = tmp_path / "in.csv"
    out = tmp_path / "out.csv"
    source.write_bytes(b"a,b\r\n1,2\r\n")

    transcode_to_utf8(source, out, "cp874")

    assert out.read_bytes() == b"a,b\r\n1,2\r\n"


def test_transcode_counts_undecodable_bytes_instead_of_failing(tmp_path: Path) -> None:
    source = tmp_path / "in.csv"
    out = tmp_path / "out.csv"
    source.write_bytes(b"a,b\n\xdb,2\n")  # 0xdb is unassigned in cp874

    replaced = transcode_to_utf8(source, out, "cp874")

    assert replaced == 1
    assert "\ufffd" in out.read_text(encoding="utf-8")


def test_transcode_reports_progress_up_to_the_file_size(tmp_path: Path) -> None:
    source = tmp_path / "in.csv"
    out = tmp_path / "out.csv"
    source.write_bytes(b"x,y\n" * 1000)
    seen: list[tuple[int, int]] = []

    transcode_to_utf8(
        source, out, "cp874", progress=lambda d, t: seen.append((d, t)), chunk_bytes=500
    )

    assert seen[-1] == (4000, 4000)
    assert [d for d, _ in seen] == sorted(d for d, _ in seen)
