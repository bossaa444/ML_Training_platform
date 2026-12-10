from typing import Any


class ConnectorError(Exception):
    """A connector cannot do what was asked. ``code`` is an API error code the frontend
    translates; ``params`` fill in its message. Neither may contain a secret."""

    def __init__(self, code: str, params: dict[str, Any] | None = None, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}
        self.detail = detail
