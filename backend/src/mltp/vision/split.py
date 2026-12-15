"""Stratified train/validation/test split of image indices. Pure: no torch, no I/O."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Split:
    train: list[int]
    val: list[int]
    test: list[int]


def class_counts(n: int, test_size: float, val_size: float) -> tuple[int, int, int]:
    """(train, val, test) sizes for a class of ``n`` images.

    test = max(1, round(n * test_size)); val = round(n * val_size); the class always keeps at
    least one train image, so test is capped at n - 1 and val at what is left after test.
    """
    test = min(max(1, round(n * test_size)), n - 1)
    val = max(0, min(round(n * val_size), n - 1 - test))
    return n - test - val, val, test


def stratified_split(labels: Sequence[str], test_size: float, val_size: float, seed: int) -> Split:
    """Split indices of ``labels`` per class into train/val/test.

    Classes are visited in sorted label order and each gets its own generator seeded with
    ``(seed, class position)``, so the result depends only on the labels, the ratios and the seed.
    Raises ``ValueError`` for a class with fewer than 2 images, ratios outside range, or a
    negative seed.
    """
    if not 0 < test_size < 1:
        raise ValueError("test_size must be in (0, 1)")
    if not 0 <= val_size < 1:
        raise ValueError("val_size must be in [0, 1)")
    if seed < 0:
        raise ValueError("seed must be >= 0")
    by_class: dict[str, list[int]] = defaultdict(list)
    for index, label in enumerate(labels):
        by_class[label].append(index)
    small = sorted(c for c, idx in by_class.items() if len(idx) < 2)
    if small:
        raise ValueError(f"each class needs at least 2 images; too few in: {small}")
    train: list[int] = []
    val: list[int] = []
    test: list[int] = []
    for position, label in enumerate(sorted(by_class)):
        indices = by_class[label]
        rng = np.random.default_rng([seed, position])
        order = [indices[i] for i in rng.permutation(len(indices))]
        n_train, n_val, n_test = class_counts(len(indices), test_size, val_size)
        test.extend(order[:n_test])
        val.extend(order[n_test : n_test + n_val])
        train.extend(order[n_test + n_val : n_test + n_val + n_train])
    return Split(train=sorted(train), val=sorted(val), test=sorted(test))
