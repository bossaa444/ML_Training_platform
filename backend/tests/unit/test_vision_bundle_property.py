"""Property 6: a modified model file is refused before it is read."""

import tempfile
from pathlib import Path
from typing import Any

import pytest
import torch
from hypothesis import given, settings
from hypothesis import strategies as st

from mltp.training.errors import ModelIntegrityError
from mltp.vision import bundle as bundle_module
from mltp.vision.bundle import load_image_bundle, save_image_bundle
from mltp.vision.catalog import build_model


def _save(path: Path, n: int) -> tuple[str, torch.nn.Module]:
    net = build_model("custom_cnn", n, {"pretrained": False})
    sha, _ = save_image_bundle(
        path,
        arch="custom_cnn",
        classes=[f"c{i}" for i in range(n)],
        img_size=32,
        mean=[0.5, 0.5, 0.5],
        std=[0.25, 0.25, 0.25],
        state_dict=net.state_dict(),
    )
    return sha, net.eval()


# Feature: image-classification, Property 6: ไฟล์โมเดลที่ถูกแก้ไขถูกปฏิเสธก่อนอ่าน
@settings(max_examples=100, deadline=None)
@given(
    n=st.integers(2, 10),
    kind=st.sampled_from(["flip", "truncate", "append"]),
    pos=st.floats(0, 1, exclude_max=True),
    extra=st.binary(min_size=1, max_size=64),
    xor=st.integers(1, 255),
)
def test_modified_file_refused_before_torch_load(
    n: int, kind: str, pos: float, extra: bytes, xor: int
) -> None:
    calls: list[Any] = []
    real = torch.load

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls.append(args)
        return real(*args, **kwargs)

    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as mp:
        path = Path(tmp) / "m.pt"
        sha, net = _save(path, n)
        original = path.read_bytes()
        mp.setattr(bundle_module.torch, "load", spy)

        # The untouched file loads and reproduces the outputs.
        x = torch.randn(2, 3, 32, 32)
        loaded = load_image_bundle(path, sha)
        with torch.no_grad():
            assert torch.equal(loaded.model(x), net(x))
        assert len(calls) == 1
        calls.clear()

        offset = int(pos * len(original))
        if kind == "flip":
            data = bytearray(original)
            data[offset] ^= xor
            changed = bytes(data)
        elif kind == "truncate":
            changed = original[:offset]
        else:
            changed = original + extra
        path.write_bytes(changed)

        with pytest.raises(ModelIntegrityError):
            load_image_bundle(path, sha)
        assert calls == []
