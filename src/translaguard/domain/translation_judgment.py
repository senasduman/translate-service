"""Vendor-neutral decisions used to evaluate a translation."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


def _validate_probability(value: float, field_name: str) -> None:
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{field_name} must be a finite value between 0 and 1")


@dataclass(frozen=True, slots=True)
class BinaryDecision:
    """Probability that a yes/no statement is true."""

    probability_true: float

    def __post_init__(self) -> None:
        _validate_probability(self.probability_true, "probability_true")


@dataclass(frozen=True, slots=True)
class CategoricalDecision:
    """Selected label plus the distribution over every allowed label."""

    value: str
    confidence: float
    probabilities: Mapping[str, float]

    def __post_init__(self) -> None:
        _validate_probability(self.confidence, "confidence")
        if not self.value:
            raise ValueError("value must not be empty")
        if self.value not in self.probabilities:
            raise ValueError("value must be present in probabilities")
        for label, probability in self.probabilities.items():
            if not label:
                raise ValueError("probability labels must not be empty")
            _validate_probability(probability, f"probabilities[{label!r}]")


@dataclass(frozen=True, slots=True)
class ScoredDecision:
    """Expected score over an ordered, model-supplied distribution."""

    score: float
    confidence: float
    probabilities: Mapping[int, float]

    def __post_init__(self) -> None:
        if not math.isfinite(self.score):
            raise ValueError("score must be finite")
        _validate_probability(self.confidence, "confidence")
        if not self.probabilities:
            raise ValueError("probabilities must not be empty")
        for level, probability in self.probabilities.items():
            if level < 0:
                raise ValueError("score levels must be non-negative")
            _validate_probability(probability, f"probabilities[{level}]")


@dataclass(frozen=True, slots=True)
class JudgmentMetadata:
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    backend: str = "unknown"

    def __post_init__(self) -> None:
        if not self.model:
            raise ValueError("model must not be empty")
        if self.input_tokens is not None and self.input_tokens < 0:
            raise ValueError("input_tokens must be non-negative")
        if self.output_tokens is not None and self.output_tokens < 0:
            raise ValueError("output_tokens must be non-negative")
        if self.latency_ms < 0:
            raise ValueError("latency_ms must be non-negative")
        if not self.backend:
            raise ValueError("backend must not be empty")


@dataclass(frozen=True, slots=True)
class SourceJudgment:
    domain: CategoricalDecision
    instruction_like_content: BinaryDecision
    stakes: ScoredDecision
    metadata: JudgmentMetadata


@dataclass(frozen=True, slots=True)
class TranslationQualityJudgment:
    meaning_preserved: BinaryDecision
    unsupported_addition: BinaryDecision
    material_omission: BinaryDecision
    tone_preserved: BinaryDecision
    metadata: JudgmentMetadata


class TranslationJudgeError(RuntimeError):
    """A safe application-facing failure from a translation judge."""


class TranslationJudge(Protocol):
    """Port implemented by local or hosted semantic decision providers."""

    async def judge_source(
        self,
        *,
        source_text: str,
        requested_source_language: str,
        target_language: str,
    ) -> SourceJudgment: ...

    async def judge_translation(
        self,
        *,
        source_text: str,
        translation: str,
        detected_source_language: str,
        target_language: str,
    ) -> TranslationQualityJudgment: ...


class TranslationDecisionAction(StrEnum):
    ACCEPT = "accept"
    RETRY = "retry"
    REVIEW = "review"
