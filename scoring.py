from config import (
    DISAGREEMENT_CONFIDENCE_CAP,
    DISAGREEMENT_LLM_THRESHOLD,
    DISAGREEMENT_STRUCTURAL_THRESHOLD,
    SHORT_TEXT_DAMPING,
    SHORT_TEXT_LLM_EXEMPT,
    SHORT_TEXT_WORD_LIMIT,
    THRESHOLD_LIKELY_AI,
    THRESHOLD_LIKELY_HUMAN,
    WEIGHT_BURSTINESS,
    WEIGHT_LLM,
    WEIGHT_LLM_META,
    WEIGHT_METADATA,
    WEIGHT_STYLO_META,
    WEIGHT_STYLOMETRIC,
)


def compute_confidence(
    llm_score: float | None,
    stylometric_score: float | None,
    burstiness_score: float | None = None,
    metadata_score: float | None = None,
    content_type: str = "text",
    word_count: int = 0,
    phrase_score: float | None = None,
) -> dict:
    """Combine signals into confidence score and attribution."""
    scores = {}
    if llm_score is not None:
        scores["llm_score"] = llm_score
    if stylometric_score is not None:
        scores["stylometric_score"] = stylometric_score
    if burstiness_score is not None:
        scores["burstiness_score"] = burstiness_score
    if metadata_score is not None:
        scores["metadata_score"] = metadata_score

    if not scores:
        return {
            "confidence": 0.5,
            "attribution": "uncertain",
            "signals": scores,
            "adjustments": ["no signals available"],
        }

    adjustments = []

    if content_type == "metadata":
        confidence = _weighted_average(
            scores,
            {
                "llm_score": WEIGHT_LLM_META,
                "stylometric_score": WEIGHT_STYLO_META,
                "metadata_score": WEIGHT_METADATA,
            },
        )
    else:
        if llm_score is None:
            confidence = _weighted_average(
                scores,
                {"stylometric_score": 0.55, "burstiness_score": 0.45},
            )
            adjustments.append("llm unavailable — redistributed weights")
        else:
            confidence = _weighted_average(
                scores,
                {
                    "llm_score": WEIGHT_LLM,
                    "stylometric_score": WEIGHT_STYLOMETRIC,
                    "burstiness_score": WEIGHT_BURSTINESS,
                },
            )

    # Agreement boost when LLM and phrase detection both flag AI
    if (
        llm_score is not None
        and phrase_score is not None
        and llm_score >= 0.70
        and phrase_score >= 0.33
    ):
        boost = min(0.12, phrase_score * 0.15)
        confidence = min(1.0, confidence + boost)
        adjustments.append(f"AI phrase agreement boost (+{boost:.2f})")

    # False-positive asymmetry cap
    if (
        llm_score is not None
        and stylometric_score is not None
        and burstiness_score is not None
        and stylometric_score < DISAGREEMENT_STRUCTURAL_THRESHOLD
        and burstiness_score < DISAGREEMENT_STRUCTURAL_THRESHOLD
        and llm_score > DISAGREEMENT_LLM_THRESHOLD
        and confidence >= THRESHOLD_LIKELY_AI
    ):
        confidence = min(confidence, DISAGREEMENT_CONFIDENCE_CAP)
        adjustments.append("disagreement cap applied — structural signals human-leaning")

    # Short text guard — skip when LLM is strongly confident
    if (
        word_count > 0
        and word_count < SHORT_TEXT_WORD_LIMIT
        and (llm_score is None or llm_score < SHORT_TEXT_LLM_EXEMPT)
    ):
        deviation = confidence - 0.5
        confidence = 0.5 + deviation * SHORT_TEXT_DAMPING
        adjustments.append(f"short text guard ({word_count} words)")

    confidence = round(max(0.0, min(1.0, confidence)), 4)
    attribution = _map_attribution(confidence)

    return {
        "confidence": confidence,
        "attribution": attribution,
        "signals": scores,
        "adjustments": adjustments,
    }


def _weighted_average(scores: dict, weights: dict) -> float:
    available = {k: v for k, v in scores.items() if k in weights and v is not None}
    if not available:
        return 0.5
    total_weight = sum(weights[k] for k in available)
    return sum(available[k] * weights[k] for k in available) / total_weight


def _map_attribution(confidence: float) -> str:
    if confidence >= THRESHOLD_LIKELY_AI:
        return "likely_ai"
    if confidence < THRESHOLD_LIKELY_HUMAN:
        return "likely_human"
    return "uncertain"
