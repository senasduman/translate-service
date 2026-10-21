import pytest

from translaguard.domain.translation import (
    AUTO_LANGUAGE,
    MAX_SOURCE_CHARACTERS,
    MAX_TRANSLATED_CHARACTERS,
    SUPPORTED_LANGUAGE_CODES,
    SUPPORTED_LANGUAGES,
    InvalidTranslationOutput,
    InvalidTranslationText,
    LanguageCode,
    ProviderTranslation,
    SourceText,
    TranslatedText,
    TranslationResponseInvalid,
    UnsupportedLanguage,
    parse_source_language,
)


def test_language_allowlist_is_unique_and_versioned() -> None:
    codes = [language.code for language in SUPPORTED_LANGUAGES]

    assert len(codes) == 33
    assert len(codes) == len(set(codes))
    assert SUPPORTED_LANGUAGE_CODES == frozenset(codes)
    assert "en" in SUPPORTED_LANGUAGE_CODES
    assert "tr" in SUPPORTED_LANGUAGE_CODES
    assert AUTO_LANGUAGE not in SUPPORTED_LANGUAGE_CODES


def test_language_code_normalizes_case_and_whitespace() -> None:
    assert LanguageCode.parse(" TR ").value == "tr"
    assert parse_source_language(" AUTO ") is None
    assert parse_source_language("EN") == LanguageCode("en")


def test_unsupported_language_is_rejected() -> None:
    with pytest.raises(UnsupportedLanguage):
        LanguageCode.parse("xx")

    with pytest.raises(UnsupportedLanguage):
        parse_source_language("xx")


def test_source_text_preserves_content_and_enforces_bounds() -> None:
    text = SourceText("  Hello\nworld  ")

    assert text.value == "  Hello\nworld  "

    with pytest.raises(InvalidTranslationText):
        SourceText("   ")

    with pytest.raises(InvalidTranslationText):
        SourceText("x" * (MAX_SOURCE_CHARACTERS + 1))


def test_translated_text_enforces_non_blank_and_upper_bound() -> None:
    assert TranslatedText("Merhaba").value == "Merhaba"

    with pytest.raises(InvalidTranslationOutput):
        TranslatedText(" ")

    with pytest.raises(InvalidTranslationOutput):
        TranslatedText("x" * (MAX_TRANSLATED_CHARACTERS + 1))


def test_provider_result_rejects_invalid_metadata() -> None:
    with pytest.raises(TranslationResponseInvalid):
        ProviderTranslation(
            translation="Merhaba",
            source_language="en",
            provider="",
            model="gemini-3.8-flash",
        )

    with pytest.raises(TranslationResponseInvalid):
        ProviderTranslation(
            translation="Merhaba",
            source_language="en",
            provider="gemini",
            model="gemini-3.8-flash",
            input_tokens=-1,
        )
