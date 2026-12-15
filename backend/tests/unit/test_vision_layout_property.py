from collections import Counter

from hypothesis import given, settings
from hypothesis import strategies as st

from mltp.vision.errors import LayoutError
from mltp.vision.layout import parse_layout

EXTS = (".jpg", ".JPEG", ".png", ".bmp", ".WebP", ".txt", ".gif", "")
NAMES = st.sampled_from(
    ["a", "b", "แมว", "猫", "x y", "", "  ", "ds", ".hid", "__MACOSX", "z" * 101]
)
FILES = st.builds(
    lambda stem, ext: stem + ext,
    st.sampled_from(["1", "2", "pic", ".h", "ไฟล์"]),
    st.sampled_from(EXTS),
)
PATHS = st.builds(
    lambda dirs, name, sep: sep.join([*dirs, name]),
    st.lists(NAMES, max_size=3),
    FILES,
    st.sampled_from(["/", "\\"]),
)


def _model(paths):
    """Independent reference of requirements 3.1-3.5 and 3.9."""
    skipped = Counter()
    cands = []
    for p in paths:
        parts = [x for x in p.replace("\\", "/").split("/") if x not in ("", ".")]
        if not parts or any(x.startswith(".") or x == "__MACOSX" for x in parts):
            skipped["hidden"] += 1
        elif parts[-1].lower().rsplit(".", 1)[-1] not in ("jpg", "jpeg", "png", "bmp", "webp") or (
            "." not in parts[-1]
        ):
            skipped["unsupported"] += 1
        else:
            cands.append((p, parts))
    wrap = (
        len({c[1][0] for c in cands}) == 1
        and all(len(c[1]) > 1 for c in cands)
        and any(len(c[1]) > 2 for c in cands)
    )
    accepted = {}
    for p, parts in cands:
        rel = parts[1:] if wrap else parts
        if len(rel) == 1:
            accepted[p] = None
        elif rel[0].strip() and len(rel[0].strip()) <= 100:
            accepted[p] = rel[0].strip()
        else:
            skipped["invalid_class"] += 1
    return accepted, skipped


# Feature: image-classification, Property 2: layout เป็น label ถูกต้องและไม่ผสม
# Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.9
@settings(max_examples=300, deadline=None)
@given(st.lists(PATHS, max_size=12, unique=True))
def test_layout_matches_model(paths):
    accepted, skipped = _model(paths)
    labels = set(accepted.values())
    if None in labels and len(labels) > 1:
        try:
            parse_layout(paths)
        except LayoutError as err:
            assert err.code == "image.mixed_layout"
        else:
            raise AssertionError("mixed layout must fail")
        return
    layout = parse_layout(paths)
    assert layout.accepted == accepted
    assert +layout.skipped == +skipped
    assert len(layout.accepted) + sum(layout.skipped.values()) == len(paths)
    assert layout.kind == ("labeled" if labels - {None} else "flat")
    for label in layout.accepted.values():
        if label is not None:
            assert label and "/" not in label and "\\" not in label
            assert label == label.strip() and len(label) <= 100
