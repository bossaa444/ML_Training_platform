"""Refuse every API request that has no valid login, except the few that start one."""

import json
from http.cookies import SimpleCookie
from typing import Any

import anyio
from starlette.types import ASGIApp, Receive, Scope, Send

from mltp.auth.service import AuthService

COOKIE = "mltp_session"
# Reachable without a login: the health check, and the calls that tell the page whether to show a
# login form and let someone log in or make the first account.
PUBLIC = frozenset(
    {"/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/setup", "/api/auth/logout"}
)


def session_token(headers: list[tuple[bytes, bytes]]) -> str | None:
    for name, value in headers:
        if name == b"cookie":
            cookie: SimpleCookie = SimpleCookie()
            try:
                cookie.load(value.decode("latin-1"))
            except Exception:  # a broken cookie header is the same as no cookie
                return None
            morsel = cookie.get(COOKIE)
            return morsel.value if morsel else None
    return None


class AuthMiddleware:
    """A plain ASGI middleware, so streams (uploads, live job events) pass through untouched."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith("/api") or path in PUBLIC:
            await self.app(scope, receive, send)
            return
        service: AuthService | None = getattr(scope["app"].state, "auth_service", None)
        token = session_token(scope.get("headers", []))
        user = await anyio.to_thread.run_sync(service.user_for_token, token) if service else None
        if user is None:
            await _refuse(send)
            return
        scope.setdefault("state", {})["user"] = user["username"]
        scope["state"]["user_id"] = user["id"]
        await self.app(scope, receive, send)


async def _refuse(send: Send) -> None:
    body: Any = json.dumps({"code": "auth.required", "params": {}}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
