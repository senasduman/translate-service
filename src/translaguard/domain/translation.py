"""Translation value objects, metadata events, errors, and the provider port."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, Self
from uuid import UUID

MAX_SOURCE_CHARACTERS = 5_000
MAX_TRANSLATED_CHARACTERS = 20_000
AUTO_LANGUAGE = "auto"
LANGUAGE_LIST_VERSION = "languages-v1"


@dataclass(frozen=True, slots=True)
class SupportedLanguage:
    """A language that the public translation contract accepts."""

    code: str
    name: str


SUPPORTED_LANGUAGES: tuple[SupportedLanguage, ...] = (
    SupportedLanguage("ar", "Arabic"),
    SupportedLanguage("bg", "Bulgarian"),
    SupportedLanguage("cs", "Czech"),
    SupportedLanguage("da", "Danish"),
    SupportedLanguage("de", "German"),
    SupportedLanguage("el", "Greek"),
    SupportedLanguage("en", "English"),
    SupportedLanguage("es", "Spanish"),
    SupportedLanguage("et", "Estonian"),
    SupportedLanguage("fi", "Finnish"),
    SupportedLanguage("fr", "French"),
    SupportedLanguage("he", "Hebrew"),
    SupportedLanguage("hu", "Hungarian"),
    SupportedLanguage("id", "Indonesian"),
    SupportedLanguage("it", "Italian"),
    SupportedLanguage("ja", "Japanese"),
    SupportedLanguage("ko", "Korean"),
    SupportedLanguage("lt", "Lithuanian"),
    SupportedLanguage("lv", "Latvian"),
    SupportedLanguage("nb", "Norwegian Bokmål"),
    SupportedLanguage("nl", "Dutch"),
    SupportedLanguage("pl", "Polish"),
    SupportedLanguage("pt", "Portuguese"),
    SupportedLanguage("ro", "Romanian"),
    SupportedLanguage("ru", "Russian"),
    SupportedLanguage("sk", "Slovak"),
    SupportedLanguage("sl", "Slovenian"),
    SupportedLanguage("sv", "Swedish"),
    SupportedLanguage("th", "Thai"),
    SupportedLanguage("tr", "Turkish"),
    SupportedLanguage("uk", "Ukrainian"),
    SupportedLanguage("vi", "Vietnamese"),
    SupportedLanguage("zh", "Chinese"),
)
SUPPORTED_LANGUAGE_CODES = frozenset(language.code for language in SUPPORTED_LANGUAGES)


class TranslationErrorKind(StrEnum):
    """Transport-neutral category used to select a public HTTP status."""

    VALIDATION = "validation"
    UNAVAILABLE = "unavailable"


class TranslationError(Exception):
    """Base class for safe, stable application-facing translation failures."""

    kind: TranslationErrorKind = TranslationErrorKind.UNAVAILABLE
    code: str = "TRANSLATION_ERROR"
    detail: str = "Translation failed."

    def __init__(self, detail: str | None = None) -> None:
        if detail is not None:
            self.detail = detail
        super().__init__(self.detail)


class InvalidTranslationText(TranslationError):
    kind = TranslationErrorKind.VALIDATION
    code = "TRANSLATION_TEXT_INVALID"
    detail = (
        f"Text must contain between 1 and {MAX_SOURCE_CHARACTERS} "
        "non-whitespace characters."
    )


class UnsupportedLanguage(TranslationError):
    kind = TranslationErrorKind.VALIDATION
    code = "TRANSLATION_LANGUAGE_UNSUPPORTED"
    detail = "The requested language is not supported."


class SourceEqualsTarget(TranslationError):
    kind = TranslationErrorKind.VALIDATION
    code = "TRANSLATION_SAME_LANGUAGE"
    detail = "Source and target languages must differ."


class TranslationUnavailable(TranslationError):
    code = "TRANSLATION_UNAVAILABLE"
    detail = "The translation provider is not configured."


class TranslationProviderUnavailable(TranslationError):
    code = "TRANSLATION_PROVIDER_UNAVAILABLE"
    detail = "The translation provider is temporarily unavailable."


class TranslationResponseInvalid(TranslationError):
    code = "TRANSLATION_RESPONSE_INVALID"
    detail = "The translation provider returned an invalid result."


class InvalidTranslationOutput(TranslationResponseInvalid):
    detail = "The translation provider returned an invalid result."


@dataclass(frozen=True, slots=True)
class LanguageCode:
    """A normalized code from the fixed supported-language allowlist."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or self.value not in SUPPORTED_LANGUAGE_CODES:
            raise UnsupportedLanguage

    @classmethod
    def parse(cls, value: str) -> Self:
        if not isinstance(value, str):
            raise UnsupportedLanguage
        return cls(value.strip().lower())


def parse_source_language(value: str) -> LanguageCode | None:
    """Return ``None`` for automatic detection, otherwise a supported code."""

    if not isinstance(value, str):
        raise UnsupportedLanguage
    normalized = value.strip().lower()
    if normalized == AUTO_LANGUAGE:
        return None
    return LanguageCode(normalized)


@dataclass(frozen=True, slots=True)
class SourceText:
    """Bounded user text. The value is never normalized or logged."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise InvalidTranslationText
        if len(self.value) > MAX_SOURCE_CHARACTERS:
            raise InvalidTranslationText


@dataclass(frozen=True, slots=True)
class TranslatedText:
    """Bounded provider output that has passed structural checks."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise InvalidTranslationOutput
        if len(self.value) > MAX_TRANSLATED_CHARACTERS:
            raise InvalidTranslationOutput


@dataclass(frozen=True, slots=True)
class ProviderTranslation:
    """Vendor-neutral result returned by a translation adapter."""

    translation: str
    source_language: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        if not self.provider.strip():
            raise TranslationResponseInvalid
        if not self.model.strip():
            raise TranslationResponseInvalid
        for token_count in (self.input_tokens, self.output_tokens):
            if token_count is None:
                continue
            if (
                isinstance(token_count, bool)
                or not isinstance(token_count, int)
                or token_count < 0
            ):
                raise TranslationResponseInvalid


@dataclass(frozen=True, slots=True)
class TranslationResult:
    """Validated translation returned to the application and HTTP layers."""

    id: UUID
    translation: TranslatedText
    source_language: LanguageCode
    target_language: LanguageCode
    provider: str
    model: str
    cached: bool
    latency_ms: int
    input_characters: int
    input_tokens: int | None
    output_tokens: int | None


class TranslationOutcome(StrEnum):
    SUCCESS = "success"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class TranslationEvent:
    """Metadata-only event. It deliberately has no source or translated text."""

    user_id: UUID
    requested_source_language: str
    detected_source_language: str | None
    target_language: str
    input_characters: int
    output_characters: int | None
    provider: str
    model: str
    cached: bool
    latency_ms: int
    outcome: TranslationOutcome
    error_code: str | None
    input_tokens: int | None
    output_tokens: int | None


class TranslationEventRecorder(Protocol):
    """Port for best-effort metadata event delivery."""

    def record(self, event: TranslationEvent) -> None: ...


class TranslationProvider(Protocol):
    """Port implemented by a concrete translation provider."""

    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def translate(
        self,
        *,
        text: SourceText,
        source_language: LanguageCode | None,
        target_language: LanguageCode,
    ) -> ProviderTranslation: ...
