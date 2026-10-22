"""Transport schemas for the versioned translation API."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from translaguard.application.translation_usage import TranslationUsageSummary
from translaguard.domain.translation import (
    MAX_SOURCE_CHARACTERS,
    SupportedLanguage,
    TranslationResult,
)


class TranslationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_SOURCE_CHARACTERS)
    source_language: str = Field(default="auto", min_length=2, max_length=16)
    target_language: str = Field(min_length=2, max_length=16)


class TranslationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    translation: str
    source_language: str
    target_language: str
    provider: str
    model: str
    cached: bool
    latency_ms: int

    @classmethod
    def from_result(cls, result: TranslationResult) -> TranslationResponse:
        return cls(
            id=result.id,
            translation=result.translation.value,
            source_language=result.source_language.value,
            target_language=result.target_language.value,
            provider=result.provider,
            model=result.model,
            cached=result.cached,
            latency_ms=result.latency_ms,
        )


class LanguageItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    name: str

    @classmethod
    def from_language(cls, language: SupportedLanguage) -> LanguageItem:
        return cls(code=language.code, name=language.name)


class UsageResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    date: date
    requests: int
    cache_hits: int
    provider_attempts: int
    input_characters: int
    output_characters: int
    input_tokens: int
    output_tokens: int

    @classmethod
    def from_summary(cls, summary: TranslationUsageSummary) -> UsageResponse:
        return cls(
            date=summary.date,
            requests=summary.requests,
            cache_hits=summary.cache_hits,
            provider_attempts=summary.provider_attempts,
            input_characters=summary.input_characters,
            output_characters=summary.output_characters,
            input_tokens=summary.input_tokens,
            output_tokens=summary.output_tokens,
        )


class LanguagesResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: str
    auto_detect: bool = True
    languages: list[LanguageItem]
