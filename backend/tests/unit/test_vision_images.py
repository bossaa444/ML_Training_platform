import io

import pytest
from PIL import Image

from mltp.vision.images import ImageInfo, ImageSkip, inspect


def _bytes(mode: str, fmt: str, size=(8, 6)) -> io.BytesIO:
    img = Image.new(mode, size)
    buf = io.BytesIO()
    img.save(buf, fmt)
    buf.seek(0)
    return buf


@pytest.mark.parametrize(
    ("mode", "fmt"),
    [
        ("L", "PNG"),
        ("L", "JPEG"),
        ("P", "PNG"),
        ("RGB", "BMP"),
        ("RGBA", "PNG"),
        ("RGBA", "WEBP"),
        ("CMYK", "JPEG"),
    ],
)
def test_good_images(mode, fmt):
    assert inspect(_bytes(mode, fmt), 10_000) == ImageInfo(fmt, 8, 6)


def test_corrupt_file():
    data = _bytes("RGB", "PNG").getvalue()
    with pytest.raises(ImageSkip) as err:
        inspect(io.BytesIO(data[: len(data) // 2]), 10_000)
    assert err.value.reason == "corrupt"


def test_truncated_data_with_good_header():
    buf = io.BytesIO()
    Image.effect_noise((64, 64), 80).convert("RGB").save(buf, "JPEG")
    data = buf.getvalue()
    with pytest.raises(ImageSkip) as err:
        inspect(io.BytesIO(data[: len(data) // 2]), 10_000)
    assert err.value.reason == "corrupt"


def test_text_file_named_jpg():
    with pytest.raises(ImageSkip) as err:
        inspect(io.BytesIO(b"hello, I am not an image\n" * 10), 10_000)
    assert err.value.reason == "corrupt"


def test_empty_file():
    with pytest.raises(ImageSkip) as err:
        inspect(io.BytesIO(b""), 10_000)
    assert err.value.reason == "corrupt"


def test_too_many_pixels_and_limit_boundary():
    buf = _bytes("RGB", "PNG", (100, 100))
    with pytest.raises(ImageSkip) as err:
        inspect(buf, 9_999)
    assert err.value.reason == "too_large"
    buf.seek(0)
    assert inspect(buf, 10_000).width == 100


def test_unsupported_format():
    with pytest.raises(ImageSkip) as err:
        inspect(_bytes("P", "GIF"), 10_000)
    assert err.value.reason == "unsupported"


def test_global_pillow_limit_is_untouched():
    before = Image.MAX_IMAGE_PIXELS
    inspect(_bytes("RGB", "PNG"), 10_000)
    with pytest.raises(ImageSkip):
        inspect(_bytes("RGB", "PNG"), 1)
    assert before == Image.MAX_IMAGE_PIXELS


def test_pillow_bomb_error_is_too_large(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    with pytest.raises(ImageSkip) as err:
        inspect(_bytes("RGB", "PNG", (100, 100)), 10**9)
    assert err.value.reason == "too_large"
