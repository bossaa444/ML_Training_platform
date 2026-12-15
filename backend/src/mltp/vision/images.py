"""Check one image with Pillow before it is accepted. No torch, no global Pillow settings."""

import warnings
from dataclasses import dataclass
from typing import BinaryIO, Literal

from PIL import Image

ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "BMP", "WEBP"})
# Images up to this many pixels are fully decoded to prove the data is good.
FULL_DECODE_PIXELS = 4_000_000

SkipReason = Literal["corrupt", "too_large", "unsupported"]


@dataclass(frozen=True)
class ImageInfo:
    format: str
    width: int
    height: int


class ImageSkip(Exception):
    """The image is not usable. ``reason`` is ``corrupt``, ``too_large`` or ``unsupported``."""

    def __init__(self, reason: SkipReason) -> None:
        super().__init__(reason)
        self.reason: SkipReason = reason


def inspect(fileobj: BinaryIO, max_pixels: int) -> ImageInfo:
    """Return format and size of the image in ``fileobj`` or raise ``ImageSkip``.

    The file is read from its beginning (Pillow rewinds it) and left at an undefined position.

    The size is read from the header and compared with ``max_pixels`` before any pixel is
    decoded. ``Image.MAX_IMAGE_PIXELS`` is left alone: Pillow's own bomb error (raised at
    twice that value) is caught and reported as ``too_large``.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            info = _read_header(fileobj, max_pixels)
            fileobj.seek(0)
            _check_data(fileobj, info)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageSkip("too_large") from exc
    except (OSError, SyntaxError, ValueError, EOFError, MemoryError, OverflowError) as exc:
        raise ImageSkip("corrupt") from exc
    return info


def _read_header(fileobj: BinaryIO, max_pixels: int) -> ImageInfo:
    with Image.open(fileobj) as img:
        width, height = img.size
        fmt = img.format or ""
    if width * height > max_pixels:
        raise ImageSkip("too_large")
    if fmt not in ALLOWED_FORMATS:
        raise ImageSkip("unsupported")
    return ImageInfo(fmt, width, height)


def _check_data(fileobj: BinaryIO, info: ImageInfo) -> None:
    with Image.open(fileobj) as img:
        img.verify()  # verify() leaves the image unusable, so it is reopened below
    if info.width * info.height <= FULL_DECODE_PIXELS:
        fileobj.seek(0)
        with Image.open(fileobj) as img:
            img.load()
