import re
import statistics


def _split_sentences(text: str) -> list[str]:
    sentences = re.split(r"[.!?]+", text)
    return [s.strip() for s in sentences if s.strip()]


def analyze_burstiness(text: str) -> dict:
    """Signal 3: Sentence-length burstiness. Returns burstiness_score 0-1 (1 = AI-like low burstiness)."""
    sentences = _split_sentences(text)

    if len(sentences) < 2:
        return {"burstiness_score": 0.5, "metrics": {"note": "insufficient sentences"}}

    lengths = [len(s.split()) for s in sentences]
    mean_len = statistics.mean(lengths)

    if mean_len == 0:
        return {"burstiness_score": 0.5, "metrics": {"note": "zero-length sentences"}}

    std_dev = statistics.stdev(lengths) if len(lengths) > 1 else 0
    burstiness = std_dev / mean_len

    # Human writing burstiness typically > 0.4; AI often < 0.25
    # Invert: low burstiness -> high AI score
    burstiness_score = max(0.0, min(1.0, 1.0 - (burstiness / 0.5)))

    return {
        "burstiness_score": round(burstiness_score, 4),
        "metrics": {
            "burstiness": round(burstiness, 4),
            "mean_sentence_length": round(mean_len, 2),
            "std_dev": round(std_dev, 2),
        },
    }
