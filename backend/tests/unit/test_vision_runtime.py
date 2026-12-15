"""vision.runtime: torch is looked up lazily and its absence gives a clear error."""

import sys
from importlib import metadata

import pytest

from mltp.training.errors import TrainError
from mltp.vision import runtime


def test_require_torch_raises_when_import_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "torch", None)  # a None entry makes `import torch` fail
    with pytest.raises(TrainError) as err:
        runtime.require_torch()
    assert err.value.code == "training.library_missing"
    assert err.value.params == {"library": "torch"}


def test_require_torch_names_missing_torchvision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "torch", object())
    monkeypatch.setitem(sys.modules, "torchvision", None)
    with pytest.raises(TrainError) as err:
        runtime.require_torch()
    assert err.value.params == {"library": "torchvision"}


def test_require_torch_passes_when_importable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "torch", object())
    monkeypatch.setitem(sys.modules, "torchvision", object())
    runtime.require_torch()


def test_torch_info_none_when_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> str:
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(runtime.metadata, "version", missing)
    assert runtime.torch_info() is None


def test_torch_info_reads_version_without_importing_torch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    monkeypatch.setattr(runtime.metadata, "version", lambda name: "9.9.9")
    assert runtime.torch_info() == {"version": "9.9.9"}
    assert "torch" not in sys.modules


def test_runtime_module_does_not_import_torch_at_load() -> None:
    assert not hasattr(runtime, "torch")
