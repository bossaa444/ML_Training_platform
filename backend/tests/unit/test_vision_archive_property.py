import stat
import tempfile
import zipfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from mltp.vision.archive import LimitState, list_entries, open_archive, write_entry

STEMS = st.sampled_from(["a", "b.jpg", "แมว", "猫.png", "x y", "pic", "1"])
GOOD_NAMES = st.builds(
    lambda dirs, stem: "/".join([*dirs, stem]),
    st.lists(st.sampled_from(["cat", "dog", "แมว", "猫", "d"]), max_size=2),
    STEMS,
)
BAD_NAMES = st.one_of(
    st.builds(lambda s: "../" + s, STEMS),
    st.builds(lambda s: "a/../../" + s, STEMS),
    st.builds(lambda s: "/" + s, STEMS),
    st.builds(lambda s: "\\" + s, STEMS),
    st.builds(lambda s: "..\\" + s, STEMS),
    st.builds(lambda s: "a\\..\\..\\" + s, STEMS),
    st.builds(lambda c, s: f"{c}:/{s}", st.sampled_from(["C", "d", "Z"]), STEMS),
    st.builds(lambda c, s: f"{c}:\\{s}", st.sampled_from(["C", "d"]), STEMS),
    STEMS,  # used with the symlink flag below
)
ENTRIES = st.one_of(
    st.tuples(GOOD_NAMES, st.just("good"), st.binary(max_size=40)),
    st.tuples(BAD_NAMES, st.just("bad"), st.binary(max_size=40)),
    st.tuples(BAD_NAMES, st.just("symlink"), st.binary(max_size=40)),
    st.tuples(st.sampled_from(["d/", "e/f/"]), st.just("dir"), st.just(b"")),
)


def _snapshot(root: Path) -> dict[str, bytes | None]:
    return {
        p.relative_to(root).as_posix(): (p.read_bytes() if p.is_file() else None)
        for p in root.rglob("*")
    }


def _is_unsafe_model(name: str) -> bool:
    parts = name.replace("\\", "/").split("/")
    return name[0] in "/\\" or (len(name) > 1 and name[1] == ":") or ".." in parts


# Feature: image-classification, Property 1: การแตก zip ปลอดภัยและไม่เสียไฟล์ที่ดี
# Validates: Requirements 4.1, 4.2, 4.7, 1.4
@settings(max_examples=150, deadline=None)
@given(st.lists(ENTRIES, max_size=10, unique_by=lambda e: e[0].replace("\\", "/")))
def test_extraction_is_safe_and_keeps_good_files(entries):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        zip_path = root / "in.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for name, kind, data in entries:
                info = zipfile.ZipInfo(name)
                if kind == "symlink":
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(info, data)
        parent = root / "parent"
        dest = parent / "dest"
        dest.mkdir(parents=True)
        outside_before = _snapshot(root)

        expected_good = [
            (n, d) for n, k, d in entries if k == "good" or (k == "bad" and not _is_unsafe_model(n))
        ]
        expected_bad = sum(
            1 for n, k, _ in entries if k == "symlink" or (k == "bad" and _is_unsafe_model(n))
        )

        written: dict[str, bytes] = {}
        with open_archive(zip_path, max_files=100) as zf:
            found, skipped = list_entries(zf)
            limit = LimitState(10_000)
            for i, entry in enumerate(found):
                stored = f"{i % 3}/{i}.jpg"
                write_entry(zf, entry.info, dest, stored, limit)
                written[stored] = zf.read(entry.info)

        assert skipped["unsafe_path"] == expected_bad
        assert len(found) == len(expected_good)
        assert sorted(written.values()) == sorted(d for _, d in expected_good)
        after = _snapshot(root)
        # Nothing appeared or changed outside dest.
        inside = {
            k: v for k, v in after.items() if k == "parent/dest" or k.startswith("parent/dest/")
        }
        outside_after = {k: v for k, v in after.items() if k not in inside}
        outside_before.pop("parent/dest", None)
        assert outside_after == outside_before
        assert {k[len("parent/dest/") :]: v for k, v in inside.items() if v is not None} == written
