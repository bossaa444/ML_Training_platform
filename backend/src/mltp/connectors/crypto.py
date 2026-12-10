"""Keep connector passwords and tokens encrypted at rest, and out of logs and responses."""

import contextlib
import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from mltp.settings import Settings

REDACTED = "***"
MIN_SECRET_LENGTH = 3  # a one or two letter "password" would blank out ordinary words


class SecretError(Exception):
    """The key is wrong or the stored secret cannot be read. ``code`` is an API error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SecretBox:
    def __init__(self, key: bytes) -> None:
        try:
            self._fernet = Fernet(key)
        except ValueError as error:
            raise SecretError("connector.secret_key_invalid") from error

    def seal(self, secret: dict[str, Any]) -> str:
        return self._fernet.encrypt(json.dumps(secret).encode()).decode()

    def open(self, token: str | None) -> dict[str, Any]:
        if not token:
            return {}
        try:
            data = json.loads(self._fernet.decrypt(token.encode()))
        except InvalidToken as error:
            raise SecretError("connector.secret_unreadable") from error
        return data if isinstance(data, dict) else {}


def load_box(settings: Settings) -> SecretBox:
    """The box for the key in ``MLTP_SECRET_KEY``, or in ``data/secret.key``, made on first use."""
    # compose passes MLTP_SECRET_KEY="" when it is unset, which must mean "no key given"
    configured = settings.secret_key.get_secret_value().strip() if settings.secret_key else ""
    if configured:
        return SecretBox(configured.encode())
    path = settings.data_dir / "secret.key"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        # "x": if the API and the worker both get here first, only one of them writes the key
        with contextlib.suppress(FileExistsError), path.open("xb") as handle:
            handle.write(Fernet.generate_key())
        with contextlib.suppress(OSError):
            os.chmod(path, 0o600)
    return SecretBox(_read_key(path))


def _read_key(path: Path) -> bytes:
    return path.read_bytes().strip()


def secret_values(secret: dict[str, Any]) -> list[str]:
    """Every string inside a secret, however deep, longest first so a long one goes before a
    shorter one it contains."""
    found: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str) and len(value) >= MIN_SECRET_LENGTH:
            found.append(value)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)

    walk(secret)
    return sorted(set(found), key=len, reverse=True)


def redact(text: str, secret: dict[str, Any]) -> str:
    """``text`` with every secret value replaced, for logs and error messages."""
    for value in secret_values(secret):
        text = text.replace(value, REDACTED)
    return text
