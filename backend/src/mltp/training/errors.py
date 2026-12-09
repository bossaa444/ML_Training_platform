"""Errors a training run can end with. ``code`` is what the interface translates."""

from typing import Any


class TrainError(Exception):
    """A run cannot go on. ``code`` is an API error code; ``params`` fill in its message."""

    def __init__(self, code: str, params: dict[str, Any] | None = None, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}
        self.detail = detail


class ModelIntegrityError(Exception):
    """A saved model file does not match the fingerprint recorded when it was saved."""
