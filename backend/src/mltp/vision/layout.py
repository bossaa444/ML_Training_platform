"""Work out the label of every image from its path inside the archive. Pure, no I/O."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from mltp.vision.errors import LayoutError

SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
MAX_LABEL_LENGTH = 100
MIN_CLASSES = 2
MIN_IMAGES_PER_CLASS = 2

SKIP_UNSUPPORTED = "unsupported"
SKIP_HIDDEN = "hidden"
SKIP_INVALID_CLASS = "invalid_class"


@dataclass
class Layout:
    """``accepted`` maps each accepted path (as given) to its label, or None when flat."""

    kind: Literal["labeled", "flat"]
    accepted: dict[str, str | None] = field(default_factory=dict)
    skipped: Counter[str] = field(default_factory=Counter)


def _split(path: str) -> list[str]:
    return [p for p in path.replace("\\", "/").split("/") if p not in ("", ".")]


def _is_hidden(parts: list[str]) -> bool:
    return any(p.startswith(".") or p == "__MACOSX" for p in parts)


def _supported(name: str) -> bool:
    return name.lower().endswith(SUPPORTED_EXTENSIONS)


def parse_layout(paths: Sequence[str]) -> Layout:
    """Split ``paths`` into accepted images with labels and skipped ones with a reason.

    Raises ``LayoutError('image.mixed_layout')`` when images sit both in the root and in
    class folders. Minimum class sizes are checked separately by ``check_minimums``.
    """
    layout = Layout(kind="flat")
    candidates: list[tuple[str, list[str]]] = []
    for path in paths:
        parts = _split(path)
        if not parts or _is_hidden(parts):
            layout.skipped[SKIP_HIDDEN] += 1
        elif not _supported(parts[-1]):
            layout.skipped[SKIP_UNSUPPORTED] += 1
        else:
            candidates.append((path, parts))

    # One wrapping folder is ignored only when it is the only top-level entry and has subfolders.
    tops = {parts[0] for _, parts in candidates}
    strip = (
        len(tops) == 1
        and all(len(parts) >= 2 for _, parts in candidates)
        and any(len(parts) >= 3 for _, parts in candidates)
    )

    in_root = 0
    in_class = 0
    for path, parts in candidates:
        rel = parts[1:] if strip else parts
        if len(rel) == 1:
            layout.accepted[path] = None
            in_root += 1
            continue
        label = rel[0].strip()
        if not label or len(label) > MAX_LABEL_LENGTH:
            layout.skipped[SKIP_INVALID_CLASS] += 1
            continue
        layout.accepted[path] = label
        in_class += 1

    if in_root and in_class:
        raise LayoutError("image.mixed_layout")
    layout.kind = "labeled" if in_class else "flat"
    return layout


def check_minimums(layout: Layout) -> None:
    """Raise ``LayoutError`` when the layout has too few images or classes to train on."""
    if not layout.accepted:
        raise LayoutError("image.no_images")
    if layout.kind == "flat":
        return
    counts = Counter(label for label in layout.accepted.values() if label is not None)
    if len(counts) < MIN_CLASSES:
        raise LayoutError("image.too_few_classes", {"count": len(counts)})
    for label in sorted(counts):
        if counts[label] < MIN_IMAGES_PER_CLASS:
            raise LayoutError("image.class_too_small", {"label": label})
