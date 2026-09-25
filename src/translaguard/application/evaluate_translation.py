"""Application use case for the experimental translation decision lab."""

from __future__ import annotations

from dataclasses import dataclass

from translaguard.application.translation_decision import (
    TranslationDecisionPolicy,
    TranslationGuardDecision,
)
from translaguard.domain.translation_judgment import (
    SourceJudgment,
    TranslationJudge,
    TranslationQualityJudgment,
)


@dataclass(frozen=True, slots=True)
class TranslationEvaluation:
    source: SourceJudgment
    quality: TranslationQualityJudgment
    decision: TranslationGuardDecision


class EvaluateTranslation:
    def __init__(
        self,
        judge: TranslationJudge,
        policy: TranslationDecisionPolicy | None = None,
    ) -> None:
        self._judge = judge
        self._policy = policy or TranslationDecisionPolicy()

    async def execute(
        self,
        *,
        source_text: str,
        translation: str,
        requested_source_language: str,
        detected_source_language: str,
        target_language: str,
    ) -> TranslationEvaluation:
        source = await self._judge.judge_source(
            source_text=source_text,
            requested_source_language=requested_source_language,
            target_language=target_language,
        )
        quality = await self._judge.judge_translation(
            source_text=source_text,
            translation=translation,
            detected_source_language=detected_source_language,
            target_language=target_language,
        )
        decision = self._policy.decide(source, quality)
        return TranslationEvaluation(source=source, quality=quality, decision=decision)
