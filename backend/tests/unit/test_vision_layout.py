import pytest

from mltp.vision.errors import LayoutError
from mltp.vision.layout import check_minimums, parse_layout


def test_labeled_basic():
    layout = parse_layout(["cat/1.jpg", "cat/2.PNG", "dog/1.jpeg", "dog/x/2.bmp"])
    assert layout.kind == "labeled"
    assert layout.accepted == {
        "cat/1.jpg": "cat",
        "cat/2.PNG": "cat",
        "dog/1.jpeg": "dog",
        "dog/x/2.bmp": "dog",
    }
    assert not layout.skipped


def test_flat():
    layout = parse_layout(["a.jpg", "b.webp"])
    assert layout.kind == "flat"
    assert layout.accepted == {"a.jpg": None, "b.webp": None}


def test_wrapping_folder_is_dropped():
    layout = parse_layout(["dataset/cat/1.jpg", "dataset/dog/1.jpg"])
    assert layout.accepted == {"dataset/cat/1.jpg": "cat", "dataset/dog/1.jpg": "dog"}


def test_single_folder_without_subfolders_is_a_class():
    layout = parse_layout(["cat/1.jpg", "cat/2.jpg"])
    assert set(layout.accepted.values()) == {"cat"}


def test_wrapping_folder_with_macosx_sibling():
    layout = parse_layout(["ds/a/1.jpg", "ds/b/1.jpg", "__MACOSX/ds/a/._1.jpg"])
    assert set(layout.accepted.values()) == {"a", "b"}
    assert layout.skipped["hidden"] == 1


def test_root_readme_does_not_block_wrapping():
    layout = parse_layout(["README.txt", "ds/a/1.jpg", "ds/b/1.jpg"])
    assert set(layout.accepted.values()) == {"a", "b"}
    assert layout.skipped["unsupported"] == 1


def test_backslashes_are_normalized():
    layout = parse_layout(["cat\\1.jpg", "dog\\1.jpg"])
    assert layout.accepted == {"cat\\1.jpg": "cat", "dog\\1.jpg": "dog"}


def test_skips_are_counted():
    paths = ["a/1.jpg", ".hidden/2.jpg", "a/.DS_Store", "a/notes.txt", "a/.x.jpg", "b/1.gif"]
    layout = parse_layout(paths)
    assert layout.skipped["hidden"] == 3
    assert layout.skipped["unsupported"] == 2
    assert len(layout.accepted) == 1


def test_thai_and_chinese_labels():
    layout = parse_layout(["แมว/1.jpg", "猫/1.jpg"])
    assert set(layout.accepted.values()) == {"แมว", "猫"}


def test_invalid_class_names_are_skipped():
    long = "x" * 101
    layout = parse_layout(["  /1.jpg", f"{long}/1.jpg", "ok/1.jpg", "x" * 100 + "/1.jpg"])
    assert layout.skipped["invalid_class"] == 2
    assert len(layout.accepted) == 2


def test_mixed_layout():
    with pytest.raises(LayoutError) as err:
        parse_layout(["a.jpg", "cat/1.jpg"])
    assert err.value.code == "image.mixed_layout"


def test_minimums():
    with pytest.raises(LayoutError) as err:
        check_minimums(parse_layout(["notes.txt"]))
    assert err.value.code == "image.no_images"
    with pytest.raises(LayoutError) as err:
        check_minimums(parse_layout(["cat/1.jpg", "cat/2.jpg"]))
    assert err.value.code == "image.too_few_classes"
    with pytest.raises(LayoutError) as err:
        check_minimums(parse_layout(["cat/1.jpg", "cat/2.jpg", "dog/1.jpg"]))
    assert err.value.code == "image.class_too_small"
    assert err.value.params == {"label": "dog"}
    check_minimums(parse_layout(["cat/1.jpg", "cat/2.jpg", "dog/1.jpg", "dog/2.jpg"]))
    check_minimums(parse_layout(["a.jpg"]))
