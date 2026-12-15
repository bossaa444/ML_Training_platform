import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from mltp.vision.data import eval_transform, to_rgb  # noqa: E402

_TRANSFORMS = {s: eval_transform(s) for s in (64, 96, 128, 224, 512)}
_BANDS = {"L": 1, "RGB": 3, "RGBA": 4, "P": 1, "CMYK": 4}


# Feature: image-classification, Property 4: การเตรียมภาพให้ tensor ที่ใช้ได้เสมอ
@settings(max_examples=120, deadline=None)
@given(
    width=st.integers(min_value=1, max_value=600),
    height=st.integers(min_value=1, max_value=600),
    mode=st.sampled_from(sorted(_BANDS)),
    img_size=st.sampled_from(sorted(_TRANSFORMS)),
    color=st.integers(min_value=0, max_value=255),
    transparent=st.booleans(),
)
def test_eval_transform_always_gives_finite_tensor(
    width: int, height: int, mode: str, img_size: int, color: int, transparent: bool
) -> None:
    fill: int | tuple[int, ...] = (
        color if _BANDS[mode] == 1 else tuple(color for _ in range(_BANDS[mode]))
    )
    img = Image.new(mode, (width, height), fill)
    if mode == "P" and transparent:
        img.info["transparency"] = 0

    transform = _TRANSFORMS[img_size]
    out = transform(to_rgb(img))
    assert tuple(out.shape) == (3, img_size, img_size)
    assert out.dtype == torch.float32
    assert bool(torch.isfinite(out).all())
    assert torch.equal(out, transform(to_rgb(img)))
