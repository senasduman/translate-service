"""Deterministic policy for turning judgments into an application action."""

from __future__ import annotations

from dataclasses import dataclass

from translaguard.domain.translation_judgment import (
    SourceJudgment,
    TranslationDecisionAction,
    TranslationQualityJudgment,
)


@dataclass(frozen=True, slots=True)
class ExperimentalDecisionThresholds:
    """Initial lab thresholds; these are not production-calibrated values."""

    meaning_accept_at: float = 0.90
    tone_accept_at: float = 0.80
    addition_accept_at_most: float = 0.10
    omission_accept_at_most: float = 0.10
    retry_meaning_below: float = 0.60
    retry_addition_at: float = 0.40
    retry_omission_at: float = 0.40
    instruction_review_at: float = 0.85
    high_stakes_review_at: float = 1.50
    minimum_score_confidence: float = 0.55
    minimum_domain_confidence: float = 0.55


@dataclass(frozen=True, slots=True)
class TranslationGuardDecision:
    action: TranslationDecisionAction
    reasons: tuple[str, ...]
    contract_version: str = "translation-guard-v1"
    experimental: bool = True


class TranslationDecisionPolicy:
    """Keep routing policy in code rather than delegating it to a model."""

    def __init__(
        self, thresholds: ExperimentalDecisionThresholds | None = None
    ) -> None:
        self._thresholds = thresholds or ExperimentalDecisionThresholds()

    def decide(
        self,
        source: SourceJudgment,
        quality: TranslationQualityJudgment,
    ) -> TranslationGuardDecision:
        thresholds = self._thresholds
        review_reasons: list[str] = []

        if source.domain.confidence < thresholds.minimum_domain_confidence:
            review_reasons.append("uncertain_domain")
        if source.stakes.confidence < thresholds.minimum_score_confidence:
            review_reasons.append("uncertain_stakes")
        if source.stakes.score >= thresholds.high_stakes_review_at:
            review_reasons.append("high_stakes_content")
        if (
            source.instruction_like_content.probability_true
            >= thresholds.instruction_review_at
        ):
            review_reasons.append("instruction_like_content")

        clear_failure_reasons: list[str] = []
        if quality.meaning_preserved.probability_true < thresholds.retry_meaning_below:
            clear_failure_reasons.append("meaning_not_preserved")
        if (
            quality.unsupported_addition.probability_true
            >= thresholds.retry_addition_at
        ):
            clear_failure_reasons.append("unsupported_addition")
        if quality.material_omission.probability_true >= thresholds.retry_omission_at:
            clear_failure_reasons.append("material_omission")

        if review_reasons:
            return TranslationGuardDecision(
                action=TranslationDecisionAction.REVIEW,
                reasons=tuple(review_reasons + clear_failure_reasons),
            )

        if clear_failure_reasons:
            return TranslationGuardDecision(
                action=TranslationDecisionAction.RETRY,
                reasons=tuple(clear_failure_reasons),
            )

        acceptance_failures: list[str] = []
        if quality.meaning_preserved.probability_true < thresholds.meaning_accept_at:
            acceptance_failures.append("meaning_uncertain")
        if (
            quality.unsupported_addition.probability_true
            > thresholds.addition_accept_at_most
        ):
            acceptance_failures.append("addition_uncertain")
        if (
            quality.material_omission.probability_true
            > thresholds.omission_accept_at_most
        ):
            acceptance_failures.append("omission_uncertain")
        if quality.tone_preserved.probability_true < thresholds.tone_accept_at:
            acceptance_failures.append("tone_uncertain")

        if acceptance_failures:
            return TranslationGuardDecision(
                action=TranslationDecisionAction.REVIEW,
                reasons=tuple(acceptance_failures),
            )

        return TranslationGuardDecision(
            action=TranslationDecisionAction.ACCEPT,
            reasons=("quality_gates_passed",),
        )
