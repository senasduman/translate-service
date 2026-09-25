from translaguard.application.translation_decision import TranslationDecisionPolicy
from translaguard.domain.translation_judgment import (
    BinaryDecision,
    CategoricalDecision,
    JudgmentMetadata,
    ScoredDecision,
    SourceJudgment,
    TranslationDecisionAction,
    TranslationQualityJudgment,
)


def metadata() -> JudgmentMetadata:
    return JudgmentMetadata(
        model="laya-test", input_tokens=10, output_tokens=0, latency_ms=12
    )


def source_judgment(
    *,
    instruction_probability: float = 0.02,
    stakes: float = 0.1,
    stakes_confidence: float = 0.9,
) -> SourceJudgment:
    return SourceJudgment(
        domain=CategoricalDecision(
            value="general",
            confidence=0.95,
            probabilities={"general": 0.95, "other": 0.05},
        ),
        instruction_like_content=BinaryDecision(instruction_probability),
        stakes=ScoredDecision(
            score=stakes,
            confidence=stakes_confidence,
            probabilities={0: 0.9, 1: 0.1, 2: 0.0},
        ),
        metadata=metadata(),
    )


def quality_judgment(
    *,
    meaning: float = 0.96,
    addition: float = 0.02,
    omission: float = 0.03,
    tone: float = 0.91,
) -> TranslationQualityJudgment:
    return TranslationQualityJudgment(
        meaning_preserved=BinaryDecision(meaning),
        unsupported_addition=BinaryDecision(addition),
        material_omission=BinaryDecision(omission),
        tone_preserved=BinaryDecision(tone),
        metadata=metadata(),
    )


def test_accepts_when_all_experimental_quality_gates_pass() -> None:
    decision = TranslationDecisionPolicy().decide(source_judgment(), quality_judgment())

    assert decision.action is TranslationDecisionAction.ACCEPT
    assert decision.reasons == ("quality_gates_passed",)
    assert decision.experimental is True


def test_retries_a_clear_quality_failure() -> None:
    decision = TranslationDecisionPolicy().decide(
        source_judgment(),
        quality_judgment(meaning=0.35, omission=0.72),
    )

    assert decision.action is TranslationDecisionAction.RETRY
    assert decision.reasons == ("meaning_not_preserved", "material_omission")


def test_routes_high_stakes_content_to_review_even_when_quality_passes() -> None:
    decision = TranslationDecisionPolicy().decide(
        source_judgment(stakes=1.8),
        quality_judgment(),
    )

    assert decision.action is TranslationDecisionAction.REVIEW
    assert "high_stakes_content" in decision.reasons


def test_routes_instruction_like_content_to_review() -> None:
    decision = TranslationDecisionPolicy().decide(
        source_judgment(instruction_probability=0.93),
        quality_judgment(),
    )

    assert decision.action is TranslationDecisionAction.REVIEW
    assert "instruction_like_content" in decision.reasons


def test_routes_gray_zone_quality_to_review() -> None:
    decision = TranslationDecisionPolicy().decide(
        source_judgment(),
        quality_judgment(meaning=0.78),
    )

    assert decision.action is TranslationDecisionAction.REVIEW
    assert decision.reasons == ("meaning_uncertain",)
