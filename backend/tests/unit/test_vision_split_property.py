from hypothesis import given, settings
from hypothesis import strategies as st

from mltp.vision.split import class_counts, stratified_split


# Feature: image-classification, Property 3: การแบ่งชุดไม่ทับซ้อนและครบทุกคลาส
@settings(max_examples=150, deadline=None)
@given(
    sizes=st.lists(st.integers(min_value=2, max_value=40), min_size=2, max_size=30),
    test_size=st.floats(min_value=0.1, max_value=0.4),
    val_size=st.floats(min_value=0.0, max_value=0.3),
    seed=st.integers(min_value=0, max_value=2**31 - 1),
)
def test_split_is_disjoint_complete_and_stratified(
    sizes: list[int], test_size: float, val_size: float, seed: int
) -> None:
    labels = [f"class_{k:02d}" for k, n in enumerate(sizes) for _ in range(n)]
    split = stratified_split(labels, test_size, val_size, seed)

    train, val, test = set(split.train), set(split.val), set(split.test)
    assert len(train) + len(val) + len(test) == len(labels)
    assert train | val | test == set(range(len(labels)))
    assert not (train & val) and not (train & test) and not (val & test)

    for k, n in enumerate(sizes):
        name = f"class_{k:02d}"
        n_train = sum(labels[i] == name for i in train)
        n_val = sum(labels[i] == name for i in val)
        n_test = sum(labels[i] == name for i in test)
        assert n_train >= 1
        assert n_test >= 1
        assert (n_train, n_val, n_test) == class_counts(n, test_size, val_size)
        # within one image of the requested share (min rules: >=1 test, >=1 train)
        assert abs(n_test - max(1, n * test_size)) <= 1 or n_test == n - 1
        assert abs(n_val - n * val_size) <= 1 or n_train == 1

    assert stratified_split(labels, test_size, val_size, seed) == split
