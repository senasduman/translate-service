"""RFC 9457 problem responses for public HTTP failures."""

from __future__ import annotations

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from translaguard.domain.authentication import AuthenticationError, AuthErrorKind
from translaguard.domain.translation import (
    RateLimitInfo,
    TranslationError,
    TranslationErrorKind,
    TranslationRateLimited,
)

_STATUS_BY_KIND: dict[AuthErrorKind, int] = {
    AuthErrorKind.VALIDATION: 422,
    AuthErrorKind.UNAUTHORIZED: 401,
    AuthErrorKind.CONFLICT: 409,
    AuthErrorKind.BAD_REQUEST: 400,
    AuthErrorKind.UNAVAILABLE: 503,
}

_TRANSLATION_STATUS_BY_KIND: dict[TranslationErrorKind, int] = {
    TranslationErrorKind.VALIDATION: 422,
    TranslationErrorKind.RATE_LIMITED: 429,
    TranslationErrorKind.UNAVAILABLE: 503,
}


class ValidationIssue(BaseModel):
    model_config = ConfigDict(frozen=True)

    location: str
    message: str


class ProblemDetail(BaseModel):
    """Stable public error body that never echoes credentials or input text."""

    model_config = ConfigDict(frozen=True)

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    code: str
    request_id: str
    errors: list[ValidationIssue] | None = None


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthenticationError)
    async def handle_authentication_error(
        request: Request,
        exc: AuthenticationError,
    ) -> JSONResponse:
        status_code = _STATUS_BY_KIND[exc.kind]
        headers = (
            {"WWW-Authenticate": 'Bearer realm="translaguard"'}
            if status_code == 401
            else None
        )
        return _problem_response(
            request=request,
            status_code=status_code,
            code=exc.code,
            detail=exc.detail,
            headers=headers,
        )

    @app.exception_handler(TranslationError)
    async def handle_translation_error(
        request: Request,
        exc: TranslationError,
    ) -> JSONResponse:
        headers: dict[str, str] | None = None
        if isinstance(exc, TranslationRateLimited):
            headers = {"Retry-After": str(exc.retry_after_seconds)}
            if exc.rate_limit is not None:
                headers.update(_rate_limit_headers(exc.rate_limit))
        return _problem_response(
            request=request,
            status_code=_TRANSLATION_STATUS_BY_KIND[exc.kind],
            code=exc.code,
            detail=exc.detail,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        errors = [
            ValidationIssue(
                location=_location(error["loc"]),
                message=str(error["msg"]),
            )
            for error in exc.errors()
        ]
        return _problem_response(
            request=request,
            status_code=422,
            code="REQUEST_VALIDATION_FAILED",
            detail="Request validation failed.",
            errors=errors,
        )


def _problem_response(
    *,
    request: Request,
    status_code: int,
    code: str,
    detail: str,
    errors: list[ValidationIssue] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ProblemDetail(
        title=HTTPStatus(status_code).phrase,
        status=status_code,
        detail=detail,
        instance=request.url.path,
        code=code,
        request_id=str(getattr(request.state, "request_id", "")),
        errors=errors,
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        media_type="application/problem+json",
        headers=headers,
    )


def _rate_limit_headers(info: RateLimitInfo) -> dict[str, str]:
    return {
        "X-RateLimit-Limit": str(info.limit),
        "X-RateLimit-Remaining": str(info.remaining),
        "X-RateLimit-Reset": str(info.reset_after_seconds),
    }


def _location(location: tuple[str | int, ...]) -> str:
    parts = [str(part) for part in location if part != "body"]
    return "body." + ".".join(parts) if parts else "body"
