"""Authenticated translation and public language-list endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from translaguard.application.translate import TranslateText
from translaguard.domain.translation import (
    LANGUAGE_LIST_VERSION,
    SUPPORTED_LANGUAGES,
)
from translaguard.presentation.http.auth.routes import CurrentUserDep
from translaguard.presentation.http.errors import ProblemDetail
from translaguard.presentation.http.translation.schemas import (
    LanguageItem,
    LanguagesResponse,
    TranslationRequest,
    TranslationResponse,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["translation"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ProblemDetail},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ProblemDetail},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ProblemDetail},
    },
)


def get_translation(request: Request) -> TranslateText:
    translation = getattr(request.app.state, "translation", None)
    if not isinstance(translation, TranslateText):
        raise TypeError("translation use case is not configured")
    return translation


TranslationDep = Annotated[TranslateText, Depends(get_translation)]


@router.post(
    "/translations",
    response_model=TranslationResponse,
    summary="Translate one text",
)
async def translate(
    payload: TranslationRequest,
    response: Response,
    current_user: CurrentUserDep,
    translation: TranslationDep,
) -> TranslationResponse:
    result = await translation.execute(
        user_id=current_user.user.id,
        text=payload.text,
        source_language=payload.source_language,
        target_language=payload.target_language,
    )
    response.headers["Cache-Control"] = "no-store"
    return TranslationResponse.from_result(result)


@router.get(
    "/languages",
    response_model=LanguagesResponse,
    summary="Return the versioned supported-language list",
)
async def languages(response: Response) -> LanguagesResponse:
    response.headers["Cache-Control"] = "public, max-age=86400"
    return LanguagesResponse(
        version=LANGUAGE_LIST_VERSION,
        auto_detect=True,
        languages=[
            LanguageItem.from_language(language) for language in SUPPORTED_LANGUAGES
        ],
    )
