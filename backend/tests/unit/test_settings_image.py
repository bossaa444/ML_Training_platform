"""Image-related settings: defaults, env names, bounds."""

import pytest
from pydantic import ValidationError

from mltp.settings import Settings

NAMES = [
    "MLTP_IMAGE_MAX_ARCHIVE_BYTES",
    "MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES",
    "MLTP_IMAGE_MAX_FILES",
    "MLTP_IMAGE_MAX_PIXELS",
    "MLTP_PREDICT_IMAGE_MAX_BYTES",
    "MLTP_IMAGE_WORKERS",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)


def make() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_defaults() -> None:
    s = make()
    assert s.image_max_archive_bytes == 4 * 1024**3
    assert s.image_max_uncompressed_bytes == 20 * 1024**3
    assert s.image_max_files == 200_000
    assert s.image_max_pixels == 50_000_000
    assert s.predict_image_max_bytes == 10 * 1024**2
    assert s.image_workers == 2


def test_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MLTP_IMAGE_MAX_ARCHIVE_BYTES", "1000")
    monkeypatch.setenv("MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES", "2000")
    monkeypatch.setenv("MLTP_IMAGE_MAX_FILES", "7")
    monkeypatch.setenv("MLTP_IMAGE_MAX_PIXELS", "4096")
    monkeypatch.setenv("MLTP_PREDICT_IMAGE_MAX_BYTES", "512")
    monkeypatch.setenv("MLTP_IMAGE_WORKERS", "0")
    s = make()
    assert (s.image_max_archive_bytes, s.image_max_uncompressed_bytes) == (1000, 2000)
    assert (s.image_max_files, s.image_max_pixels) == (7, 4096)
    assert (s.predict_image_max_bytes, s.image_workers) == (512, 0)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MLTP_IMAGE_MAX_ARCHIVE_BYTES", "0"),
        ("MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES", "-1"),
        ("MLTP_IMAGE_MAX_FILES", "0"),
        ("MLTP_IMAGE_MAX_PIXELS", "0"),
        ("MLTP_PREDICT_IMAGE_MAX_BYTES", "0"),
        ("MLTP_IMAGE_WORKERS", "-1"),
        ("MLTP_IMAGE_WORKERS", "33"),
        ("MLTP_IMAGE_MAX_FILES", "many"),
    ],
)
def test_invalid_values_rejected(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        make()
