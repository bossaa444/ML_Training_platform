from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from mltp.auth.deps import Auth
from mltp.auth.middleware import COOKIE, session_token
from mltp.auth.schemas import Credentials, PasswordChange, StatusOut, UserOut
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
    return UserOut(id=user["id"], username=user["username"])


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


@router.get("/users", response_model=list[UserOut])
def list_users(auth: Auth, settings: Config) -> list[UserOut]:
    _require_enabled(settings)
    return [UserOut.model_validate(u) for u in auth.list_users()]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: Credentials, auth: Auth, settings: Config) -> UserOut:
    """Add an account. Everyone who can log in may add another, since all are equal."""
    _require_enabled(settings)
    try:
        user = auth.create_user(body.username, body.password)
    except AuthError as error:
        raise _refuse(error) from error
    return UserOut(id=user["id"], username=user["username"])
