"""Construct the configured local translation judge."""

from translaguard.infrastructure.ollaya_translation_judge import (
    OllayaTranslationJudge,
)
from translaguard.infrastructure.settings import Settings


def build_translation_judge(settings: Settings) -> OllayaTranslationJudge | None:
    """Return the configured judge, or ``None`` when the lab is disabled."""

    if not settings.decision_enabled:
        return None

    api_key = settings.decision_api_key
    assert api_key is not None  # Settings validates enabled backends.

    base_url = settings.decision_base_url
    assert base_url is not None  # Settings validates enabled decision mode.

    return OllayaTranslationJudge(
        api_key=api_key.get_secret_value(),
        base_url=str(base_url),
        model=settings.decision_model,
    )
