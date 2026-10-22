"""Translation value objects, metadata events, errors, and the provider port."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol, Self
from uuid import UUID, uuid4

MAX_SOURCE_CHARACTERS = 5_000
MAX_TRANSLATED_CHARACTERS = 20_000
AUTO_LANGUAGE = "auto"
LANGUAGE_LIST_VERSION = "languages-v1"
CACHE_KEY_VERSION = "translation-cache-v1"
TRANSLATION_PROMPT_VERSION = "translation-json-v1"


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
    RATE_LIMITED = "rate_limited"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class RateLimitInfo:
    """Public rate-limit snapshot for response headers and errors."""

    limit: int
    remaining: int
    reset_after_seconds: int

    def __post_init__(self) -> None:
        if self.limit < 1 or self.remaining < 0 or self.reset_after_seconds < 0:
            raise ValueError("invalid rate-limit snapshot")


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


class TranslationInfrastructureUnavailable(TranslationError):
    code = "TRANSLATION_INFRASTRUCTURE_UNAVAILABLE"
    detail = "The translation service is temporarily unavailable."


class TranslationUsageUnavailable(TranslationError):
    code = "TRANSLATION_USAGE_UNAVAILABLE"
    detail = "Translation usage is temporarily unavailable."


class TranslationRateLimited(TranslationError):
    kind = TranslationErrorKind.RATE_LIMITED
    code = "TRANSLATION_RATE_LIMITED"
    detail = "Translation rate limit exceeded. Retry later."

    def __init__(
        self,
        *,
        retry_after_seconds: int,
        limit: int | None = None,
        remaining: int = 0,
        reset_after_seconds: int | None = None,
    ) -> None:
        super().__init__()
        self.retry_after_seconds = max(1, retry_after_seconds)
        self.rate_limit = (
            RateLimitInfo(
                limit=limit,
                remaining=remaining,
                reset_after_seconds=(
                    self.retry_after_seconds
                    if reset_after_seconds is None
                    else max(0, reset_after_seconds)
                ),
            )
            if limit is not None
            else None
        )


class TranslationProviderUnavailable(TranslationError):
    code = "TRANSLATION_PROVIDER_UNAVAILABLE"
    detail = "The translation provider is temporarily unavailable."


class TranslationProviderQuotaExhausted(TranslationError):
    code = "TRANSLATION_PROVIDER_QUOTA_EXHAUSTED"
    detail = "The translation provider quota is temporarily exhausted."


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
    rate_limit: RateLimitInfo | None = None


@dataclass(frozen=True, slots=True)
class CachedTranslation:
    """Plaintext cache payload after authenticated decryption."""

    translation: str
    source_language: str
    provider: str
    model: str

    def __post_init__(self) -> None:
        if not all(
            isinstance(value, str) and value.strip()
            for value in (
                self.translation,
                self.source_language,
                self.provider,
                self.model,
            )
        ):
            raise ValueError("invalid cached translation")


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
    provider_attempts: int = 0
    event_id: UUID = field(default_factory=uuid4)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class TranslationEventRecorder(Protocol):
    """Port for best-effort metadata event delivery."""

    async def record(self, event: TranslationEvent) -> None: ...


class TranslationCache(Protocol):
    """Encrypted translation storage. Cached values are already decrypted."""

    async def get(self, key: str) -> CachedTranslation | None: ...

    async def put(
        self,
        key: str,
        value: CachedTranslation,
        *,
        ttl_seconds: int,
    ) -> None: ...

    async def delete(self, key: str) -> None: ...


class TranslationCacheKeyFactory(Protocol):
    """Port that derives an opaque key without exposing source text."""

    def create(
        self,
        *,
        text: SourceText,
        source_language: str,
        target_language: LanguageCode,
        provider: str,
        model: str,
        prompt_version: str,
    ) -> str: ...


class TranslationLockToken(Protocol):
    """A held distributed lock that releases only with its owner token."""

    async def release(self) -> None: ...


class TranslationLock(Protocol):
    """Port for a short-lived distributed lock."""

    async def acquire(self, key: str) -> TranslationLockToken | None: ...


class TranslationRateLimiter(Protocol):
    """Port for request and provider-attempt budgets."""

    async def consume_user_request(self, *, user_id: UUID) -> RateLimitInfo: ...

    async def consume_provider_attempt(self, *, user_id: UUID) -> None: ...


@dataclass(frozen=True, slots=True)
class TranslationUsageCounts:
    """Metadata-only aggregate for one user and time window."""

    requests: int
    cache_hits: int
    provider_attempts: int
    input_characters: int
    output_characters: int
    input_tokens: int
    output_tokens: int


class TranslationUsageRepository(Protocol):
    """Port for metadata-only persistence and aggregate queries."""

    async def record(self, event: TranslationEvent) -> None: ...

    async def summarize(
        self,
        *,
        user_id: UUID,
        start: datetime,
        end: datetime,
    ) -> TranslationUsageCounts: ...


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
