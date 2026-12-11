from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from mltp.access.policy import GlobalRole
from mltp.auth.deps import Auth
from mltp.auth.middleware import COOKIE, session_token
from mltp.auth.schemas import (
    Credentials,
    PasswordChange,
    StatusOut,
    UserListItem,
    UserOut,
    UserUpdate,
)
from mltp.auth.service import AuthError
from mltp.core.errors import ApiError
from mltp.settings import Settings

router = APIRouter(prefix="/api", tags=["auth"])

STATUS = {
    "auth.invalid_login": 401,
    "auth.too_many_attempts": 429,
    "auth.setup_done": 409,
    "auth.username_taken": 409,
    "auth.wrong_password": 403,
    "auth.forbidden": 403,
    "users.last_admin": 409,
    "users.not_found": 404,
}


def get_settings_for_auth(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


Config = Annotated[Settings, Depends(get_settings_for_auth)]


def _refuse(error: AuthError) -> ApiError:
    return ApiError(STATUS.get(error.code, 422), error.code, error.params)


def _secure(request: Request, settings: Settings) -> bool:
    if settings.cookie_secure == "always":
        return True
    if settings.cookie_secure == "never":
        return False
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def _start(response: Response, request: Request, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=_secure(request, settings),
        path="/",
    )


def _require_enabled(settings: Settings) -> None:
    if not settings.auth_enabled:
        raise ApiError(409, "auth.disabled")


def _ip(request: Request) -> str:
    # Only the address that connected: a forwarding header can be written by anyone
    return request.client.host if request.client else "unknown"


@router.get("/auth/status", response_model=StatusOut)
def status(request: Request, auth: Auth, settings: Config) -> StatusOut:
    """What the login page needs to know before anyone has logged in."""
    if not settings.auth_enabled:
        return StatusOut(enabled=False, setup_required=False, user=None)
    user = auth.user_for_token(session_token(request.scope.get("headers", [])))
    return StatusOut(
        enabled=True,
        setup_required=auth.user_count() == 0,
        user=UserOut.model_validate(user) if user else None,
    )


@router.post("/auth/setup", response_model=UserOut, status_code=201)
def setup(
    body: Credentials, request: Request, response: Response, auth: Auth, settings: Config
) -> UserOut:
    """Make the first account, at installation. Refused as soon as any account exists."""
    _require_enabled(settings)
    try:
        user = auth.create_first_user(body.username, body.password)
        _, token = auth.login(body.username, body.password, _ip(request))
    except AuthError as error:
        raise _refuse(error) from error
    _start(response, request, settings, token)
    return UserOut.model_validate(user)


@router.post("/auth/login", response_model=UserOut)
def login(
    body: Credentials, request: Request, response: Response, auth: Auth, settings: Config
) -> UserOut | JSONResponse:
    _require_enabled(settings)
    try:
        user, token = auth.login(body.username, body.password, _ip(request))
    except AuthError as error:
        headers = (
            {"Retry-After": str(error.params["retry_seconds"])}
            if error.code == "auth.too_many_attempts"
            else None
        )
        return JSONResponse(
            status_code=STATUS.get(error.code, 422),
            content={"code": error.code, "params": error.params},
            headers=headers,
        )
    _start(response, request, settings, token)
    return UserOut.model_validate(user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, auth: Auth) -> Response:
    auth.end_session(session_token(request.scope.get("headers", [])))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/auth/me", response_model=UserOut)
def me(request: Request, auth: Auth) -> UserOut:
    user = auth.user_for_token(session_token(request.scope.get("headers", [])))
    if user is None:
        raise ApiError(401, "auth.required")
    return UserOut.model_validate(user)


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, auth: Auth) -> Response:
    """Change your own password. Every login of this account ends, this one too."""
    user = auth.user_for_token(session_token(request.scope.get("headers", [])))
    if user is None:
        raise ApiError(401, "auth.required")
    try:
        auth.change_password(user["id"], body.current, body.new)
    except AuthError as error:
        raise _refuse(error) from error
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


def _caller(request: Request, auth: Auth) -> dict[str, Any]:
    user = auth.user_for_token(session_token(request.scope.get("headers", [])))
    if user is None:
        raise ApiError(401, "auth.required")
    return user


def _require_admin(request: Request, auth: Auth, settings: Settings) -> None:
    """Admin only. With login switched off everyone is treated as an admin."""
    if not settings.auth_enabled:
        return
    if _caller(request, auth).get("role") != "admin":
        raise ApiError(403, "auth.forbidden")


@router.get("/users", response_model=list[UserListItem], response_model_exclude_none=True)
def list_users(request: Request, auth: Auth, settings: Config) -> list[UserListItem]:
    """Any logged-in user may list accounts (to pick project members). Only an admin sees
    roles and dates."""
    _require_enabled(settings)
    caller = _caller(request, auth)
    if caller.get("role") == "admin":
        return [UserListItem.model_validate(u) for u in auth.list_users()]
    return [
        UserListItem(id=u["id"], username=u["username"], disabled=u["disabled"])
        for u in auth.list_users()
    ]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: Credentials, request: Request, auth: Auth, settings: Config) -> UserOut:
    """Add an account. Admin only."""
    _require_enabled(settings)
    _require_admin(request, auth, settings)
    try:
        user = auth.create_user(body.username, body.password, GlobalRole(body.role))
    except AuthError as error:
        raise _refuse(error) from error
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int, body: UserUpdate, request: Request, auth: Auth, settings: Config
) -> UserOut:
    """Change an account's role or turn it off or on. Admin only."""
    _require_enabled(settings)
    _require_admin(request, auth, settings)
    try:
        user = auth.update_user(
            user_id,
            role=GlobalRole(body.role) if body.role is not None else None,
            disabled=body.disabled,
        )
    except AuthError as error:
        raise _refuse(error) from error
    return UserOut.model_validate(user)
