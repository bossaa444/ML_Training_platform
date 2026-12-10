from typing import Annotated, cast

from fastapi import Depends, Request

from mltp.auth.service import AuthService


def get_auth(request: Request) -> AuthService:
    return cast(AuthService, request.app.state.auth_service)


def current_username(request: Request) -> str | None:
    """Who is asking, or ``None`` when logins are switched off."""
    user = request.scope.get("state", {}).get("user")
    return str(user) if user else None


Auth = Annotated[AuthService, Depends(get_auth)]
CurrentUser = Annotated[str | None, Depends(current_username)]
