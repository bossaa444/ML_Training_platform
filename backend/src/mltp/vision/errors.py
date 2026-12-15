"""Errors the image import can end with. ``code`` is an API error code the frontend translates."""

from typing import Any


class VisionError(Exception):
    """An image import cannot go on. ``params`` fill in the message of ``code``."""

    def __init__(self, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}


class LayoutError(VisionError):
    """The folder structure of the images cannot be used."""


class ArchiveError(VisionError):
    """The zip cannot be read safely."""
