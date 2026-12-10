"""Accounts, sessions and the count of wrong passwords.

Everyone has the same rights, so there are no roles. Passwords are kept as Argon2 hashes. A
session token is random and long; only its SHA-256 is stored.
"""

import hashlib
import re
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import Engine, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from mltp.auth.tables import login_failures, sessions, users

Record = dict[str, Any]

USERNAME = re.compile(r"^[\w.@-]{1,64}$")
MIN_PASSWORD = 8
MAX_PASSWORD = 200

_hasher = PasswordHasher()
# Checked when the user name is unknown, so a wrong name and a wrong password take as long
_DUMMY = _hasher.hash("not-a-real-password")


class AuthError(Exception):
    """``code`` is an API error code the frontend translates."""

    def __init__(self, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value else None


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_new_credentials(username: str, password: str) -> str:
    """The user name to store, or an ``AuthError`` saying what is wrong."""
    name = username.strip()
    if not USERNAME.match(name):
        raise AuthError("auth.username_invalid")
    if len(password) < MIN_PASSWORD:
        raise AuthError("auth.password_too_short", {"min": MIN_PASSWORD})
    if len(password) > MAX_PASSWORD:
        raise AuthError("auth.password_too_long", {"max": MAX_PASSWORD})
    return name


def _public(row: Any) -> Record:
    return {
        "id": row["id"],
        "username": row["username"],
        "created_at": _aware(row["created_at"]),
        "last_login_at": _aware(row["last_login_at"]),
    }


class AuthService:
    def __init__(
        self,
        engine: Engine,
        *,
        session_hours: int = 12,
        max_failures: int = 5,
        window_minutes: int = 15,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self.engine = engine
        self.session_hours = session_hours
        self.max_failures = max_failures
        self.window = timedelta(minutes=window_minutes)
        self._now = clock

    # ---- accounts --------------------------------------------------------------------

    def user_count(self) -> int:
        with self.engine.connect() as conn:
            return int(conn.execute(select(func.count()).select_from(users)).scalar_one())

    def create_user(self, username: str, password: str) -> Record:
        name = check_new_credentials(username, password)
        try:
            with self.engine.begin() as conn:
                key = conn.execute(
                    insert(users).values(
                        username=name,
                        username_key=name.casefold(),
                        password_hash=_hasher.hash(password),
                        created_at=self._now(),
                    )
                ).inserted_primary_key
        except IntegrityError as error:
            raise AuthError("auth.username_taken") from error
        if key is None:
            raise RuntimeError("insert did not return a primary key")
        return {"id": int(key[0]), "username": name}

    def create_first_user(self, username: str, password: str) -> Record:
        """The account made at installation. Refused once any account exists."""
        if self.user_count() > 0:
            raise AuthError("auth.setup_done")
        return self.create_user(username, password)

    def list_users(self) -> list[Record]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(users).order_by(users.c.id)).mappings().all()
        return [_public(r) for r in rows]

    def change_password(self, user_id: int, current: str, new: str) -> None:
        with self.engine.connect() as conn:
            row = conn.execute(select(users).where(users.c.id == user_id)).mappings().first()
        if row is None or not self._matches(row["password_hash"], current):
            raise AuthError("auth.wrong_password")
        check_new_credentials(row["username"], new)
        with self.engine.begin() as conn:
            conn.execute(
                update(users).where(users.c.id == user_id).values(password_hash=_hasher.hash(new))
            )
            conn.execute(delete(sessions).where(sessions.c.user_id == user_id))

    @staticmethod
    def _matches(stored: str, password: str) -> bool:
        try:
            return _hasher.verify(stored, password)
        except (VerifyMismatchError, InvalidHashError):
            return False

    # ---- login and sessions ----------------------------------------------------------

    def retry_after(self, username: str, ip: str) -> int:
        """Seconds until another try is allowed, or 0 if one is allowed now."""
        key = username.strip().casefold()[:64]
        since = self._now() - self.window
        with self.engine.connect() as conn:
            for column, value, limit in (
                (login_failures.c.username_key, key, self.max_failures),
                (login_failures.c.ip, ip[:64], self.max_failures * 4),
            ):
                times = (
                    conn.execute(
                        select(login_failures.c.at)
                        .where(column == value, login_failures.c.at > since)
                        .order_by(login_failures.c.at.desc())
                    )
                    .scalars()
                    .all()
                )
                if len(times) >= limit:
                    # allowed again when the oldest failure that counts has left the window
                    oldest = times[limit - 1]
                    return max(1, int((oldest + self.window - self._now()).total_seconds()) + 1)
        return 0

    def login(self, username: str, password: str, ip: str) -> tuple[Record, str]:
        """The user and a new session token, or an ``AuthError``."""
        wait = self.retry_after(username, ip)
        if wait:
            raise AuthError("auth.too_many_attempts", {"retry_seconds": wait})
        key = username.strip().casefold()[:64]
        with self.engine.connect() as conn:
            row = conn.execute(select(users).where(users.c.username_key == key)).mappings().first()
        ok = self._matches(row["password_hash"] if row else _DUMMY, password) and row is not None
        if not ok or row is None:
            self._record_failure(key, ip)
            raise AuthError("auth.invalid_login")
        with self.engine.begin() as conn:
            conn.execute(delete(login_failures).where(login_failures.c.username_key == key))
            conn.execute(
                update(users).where(users.c.id == row["id"]).values(last_login_at=self._now())
            )
        if _hasher.check_needs_rehash(row["password_hash"]):
            with self.engine.begin() as conn:
                conn.execute(
                    update(users)
                    .where(users.c.id == row["id"])
                    .values(password_hash=_hasher.hash(password))
                )
        return _public(row), self.start_session(row["id"])

    def _record_failure(self, key: str, ip: str) -> None:
        now = self._now()
        with self.engine.begin() as conn:
            conn.execute(delete(login_failures).where(login_failures.c.at < now - self.window))
            conn.execute(insert(login_failures).values(username_key=key, ip=ip[:64], at=now))

    def start_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        now = self._now()
        with self.engine.begin() as conn:
            conn.execute(delete(sessions).where(sessions.c.expires_at < now))
            conn.execute(
                insert(sessions).values(
                    token_hash=token_hash(token),
                    user_id=user_id,
                    created_at=now,
                    expires_at=now + timedelta(hours=self.session_hours),
                )
            )
        return token

    def user_for_token(self, token: str | None) -> Record | None:
        """The user a session token belongs to, if the session is still good."""
        if not token:
            return None
        with self.engine.connect() as conn:
            row = (
                conn.execute(
                    select(users, sessions.c.expires_at)
                    .select_from(sessions.join(users, users.c.id == sessions.c.user_id))
                    .where(sessions.c.token_hash == token_hash(token))
                )
                .mappings()
                .first()
            )
        if row is None or row["expires_at"] <= self._now():
            return None
        return _public(row)

    def end_session(self, token: str | None) -> None:
        if token:
            with self.engine.begin() as conn:
                conn.execute(delete(sessions).where(sessions.c.token_hash == token_hash(token)))
