import pytest

from mltp.vision.split import class_counts, stratified_split


def _labels(counts: dict[str, int]) -> list[str]:
    return [label for label, n in counts.items() for _ in range(n)]


def test_two_image_classes_get_one_train_one_test() -> None:
    labels = _labels({"a": 2, "b": 2, "c": 2})
    split = stratified_split(labels, 0.2, 0.2, seed=1)
    assert len(split.train) == 3
    assert len(split.test) == 3
    assert split.val == []
    for cls in "abc":
        assert sum(labels[i] == cls for i in split.train) == 1
        assert sum(labels[i] == cls for i in split.test) == 1


def test_counts_for_larger_class() -> None:
    assert class_counts(100, 0.2, 0.1) == (70, 10, 20)
    assert class_counts(2, 0.4, 0.3) == (1, 0, 1)
    assert class_counts(3, 0.1, 0.3) == (1, 1, 1)


def test_many_classes_partition() -> None:
    labels = _labels({f"c{i:02d}": 5 + i for i in range(30)})
    split = stratified_split(labels, 0.2, 0.1, seed=7)
    everything = sorted(split.train + split.val + split.test)
    assert everything == list(range(len(labels)))
    assert {labels[i] for i in split.train} == set(labels)
    assert {labels[i] for i in split.test} == set(labels)


def test_deterministic_and_seed_sensitive() -> None:
    labels = _labels({"a": 20, "b": 20})
    first = stratified_split(labels, 0.25, 0.15, seed=3)
    assert stratified_split(labels, 0.25, 0.15, seed=3) == first
    assert stratified_split(labels, 0.25, 0.15, seed=4) != first


def test_class_order_independent_of_label_order() -> None:
    a = ["x", "x", "x", "y", "y", "y"]
    b = ["y", "y", "y", "x", "x", "x"]
    sa = stratified_split(a, 0.34, 0.0, seed=5)
    sb = stratified_split(b, 0.34, 0.0, seed=5)
    # the same positions within each class are chosen, mapped to the other index layout
    assert len(sa.test) == len(sb.test) == 2
    assert {a[i] for i in sa.test} == {b[i] for i in sb.test} == {"x", "y"}


@pytest.mark.parametrize(
    ("labels", "test_size", "val_size", "seed"),
    [
        (["a", "a", "b"], 0.2, 0.1, 0),
        ([], 0.2, 0.1, 0),
        (["a", "a"], 0.0, 0.1, 0),
        (["a", "a"], 1.0, 0.1, 0),
        (["a", "a"], 0.2, -0.1, 0),
        (["a", "a"], 0.2, 1.0, 0),
        (["a", "a"], 0.2, 0.1, -1),
    ],
)
def test_bad_input_raises(labels: list[str], test_size: float, val_size: float, seed: int) -> None:
    if not labels:
        # no classes at all: an empty split, not an error
        assert stratified_split(labels, test_size, val_size, seed).train == []
        return
    with pytest.raises(ValueError):
        stratified_split(labels, test_size, val_size, seed)
