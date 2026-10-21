"""Authentication HTTP routes and cookie handling."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from translaguard.application.authentication import (
    AuthenticatedUser,
    Authentication,
)
from translaguard.domain.authentication import (
    AccessTokenInvalid,
    RefreshTokenRequired,
)
from translaguard.presentation.http.auth.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    UserResponse,
)
from translaguard.presentation.http.errors import ProblemDetail

_COOKIE_PATH = "/api/v1/auth"
_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="AccessToken")


@dataclass(frozen=True, slots=True)
class AuthCookies:
    name: str
    secure: bool
    max_age: int


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["auth"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ProblemDetail},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ProblemDetail},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ProblemDetail},
    },
)


def get_authentication(request: Request) -> Authentication:
    authentication = getattr(request.app.state, "authentication", None)
    if not isinstance(authentication, Authentication):
        raise TypeError("authentication use cases are not configured")
    return authentication


def get_auth_cookies(request: Request) -> AuthCookies:
    cookies = getattr(request.app.state, "auth_cookies", None)
    if not isinstance(cookies, AuthCookies):
        raise TypeError("authentication cookies are not configured")
    return cookies


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_bearer_scheme),
    ],
    authentication: Annotated[Authentication, Depends(get_authentication)],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AccessTokenInvalid
    return await authentication.authenticate.execute(
        access_token=credentials.credentials
    )


AuthenticationDep = Annotated[Authentication, Depends(get_authentication)]
CookiesDep = Annotated[AuthCookies, Depends(get_auth_cookies)]
CurrentUserDep = Annotated[AuthenticatedUser, Depends(get_current_user)]


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account after Turnstile verification",
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ProblemDetail},
        status.HTTP_409_CONFLICT: {"model": ProblemDetail},
    },
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    authentication: AuthenticationDep,
    cookies: CookiesDep,
) -> AuthResponse:
    result = await authentication.register.execute(
        username=payload.username,
        password=payload.password.get_secret_value(),
        turnstile_token=payload.turnstile_token.get_secret_value(),
        remote_ip=request.client.host if request.client is not None else None,
    )
    _set_refresh_cookie(response, cookies, result.refresh_token)
    response.headers["Cache-Control"] = "no-store"
    return AuthResponse.from_session(result)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Create access and refresh credentials",
)
async def login(
    payload: LoginRequest,
    response: Response,
    authentication: AuthenticationDep,
    cookies: CookiesDep,
) -> AuthResponse:
    result = await authentication.login.execute(
        username=payload.username,
        password=payload.password.get_secret_value(),
    )
    _set_refresh_cookie(response, cookies, result.refresh_token)
    response.headers["Cache-Control"] = "no-store"
    return AuthResponse.from_session(result)


@router.post(
    "/refresh",
    response_model=RefreshResponse,
    summary="Rotate a refresh token and issue a new access token",
)
async def refresh(
    request: Request,
    response: Response,
    authentication: AuthenticationDep,
    cookies: CookiesDep,
    payload: RefreshRequest | None = None,
) -> RefreshResponse:
    raw_token = _selected_refresh_token(
        request,
        cookies,
        payload.refresh_token.get_secret_value()
        if payload is not None and payload.refresh_token is not None
        else None,
    )
    if raw_token is None:
        raise RefreshTokenRequired

    result = await authentication.rotate.execute(refresh_token=raw_token)
    _set_refresh_cookie(response, cookies, result.refresh_token)
    response.headers["Cache-Control"] = "no-store"
    return RefreshResponse.from_rotated_session(result)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Revoke the active session and access-token JTI",
)
async def logout(
    request: Request,
    response: Response,
    current_user: CurrentUserDep,
    authentication: AuthenticationDep,
    cookies: CookiesDep,
    payload: LogoutRequest | None = None,
) -> None:
    raw_token = _selected_refresh_token(
        request,
        cookies,
        payload.refresh_token.get_secret_value()
        if payload is not None and payload.refresh_token is not None
        else None,
    )
    await authentication.logout.execute(
        user_id=current_user.user.id,
        jti=current_user.claims.jti,
        access_expires_at=current_user.claims.expires_at,
        refresh_token=raw_token,
    )
    _clear_refresh_cookie(response, cookies)
    response.headers["Cache-Control"] = "no-store"


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Return the current user",
)
async def me(
    response: Response,
    current_user: CurrentUserDep,
) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.from_user(current_user.user)


def _selected_refresh_token(
    request: Request,
    cookies: AuthCookies,
    body_token: str | None,
) -> str | None:
    cookie_token = request.cookies.get(cookies.name)
    if cookie_token:
        return cookie_token
    return body_token


def _set_refresh_cookie(
    response: Response,
    cookies: AuthCookies,
    raw_token: str,
) -> None:
    response.set_cookie(
        key=cookies.name,
        value=raw_token,
        max_age=cookies.max_age,
        httponly=True,
        secure=cookies.secure,
        samesite="strict",
        path=_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response, cookies: AuthCookies) -> None:
    response.delete_cookie(
        key=cookies.name,
        path=_COOKIE_PATH,
        secure=cookies.secure,
        httponly=True,
        samesite="strict",
    )
