import re
import statistics

AI_PHRASES = [
    r"\bit is important to note\b",
    r"\bfurthermore\b",
    r"\bin conclusion\b",
    r"\bparadigm\b",
    r"\bstakeholders\b",
    r"\bessential to consider\b",
    r"\btransformative\b",
    r"\bequally important\b",
    r"\bnavigate the complexities\b",
    r"\bin today's world\b",
    r"\bleverage\b",
    r"\butilize\b",
    r"\bcomprehensive\b",
    r"\brobust\b",
    r"\bseamless\b",
]


def _split_sentences(text: str) -> list[str]:
    sentences = re.split(r"[.!?]+", text)
    return [s.strip() for s in sentences if s.strip()]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\b[a-zA-Z']+\b", text.lower())


def analyze_stylometric(text: str) -> dict:
    """Signal 2: Stylometric heuristics. Returns stylometric_score 0-1 (1 = AI-like)."""
    sentences = _split_sentences(text)
    words = _tokenize(text)

    if len(words) < 10:
        return {"stylometric_score": 0.5, "metrics": {"note": "insufficient text"}}

    # Sentence length coefficient of variation (low CV = AI-like uniformity)
    if len(sentences) >= 2:
        sent_lengths = [len(_tokenize(s)) for s in sentences]
        mean_len = statistics.mean(sent_lengths)
        cv = statistics.stdev(sent_lengths) / mean_len if mean_len > 0 else 0
        cv_score = max(0.0, min(1.0, 1.0 - (cv / 0.55)))
    else:
        cv_score = 0.5

    # Type-token ratio — very low TTR suggests repetitive AI vocabulary
    ttr = len(set(words)) / len(words)
    if ttr < 0.45:
        ttr_score = min(1.0, (0.55 - ttr) / 0.25)
    elif ttr > 0.85:
        ttr_score = 0.35
    else:
        ttr_score = max(0.0, 0.5 - abs(ttr - 0.65) * 0.8)

    # AI transition phrase density
    text_lower = text.lower()
    phrase_hits = sum(1 for p in AI_PHRASES if re.search(p, text_lower))
    phrase_score = min(1.0, phrase_hits / 3.0)

    # Average word length — formal AI prose tends toward longer words
    avg_word_len = sum(len(w) for w in words) / len(words)
    if avg_word_len > 5.5:
        word_len_score = min(1.0, (avg_word_len - 4.5) / 2.5)
    elif avg_word_len < 4.0:
        word_len_score = max(0.0, (4.0 - avg_word_len) / 2.0)
    else:
        word_len_score = 0.3

    # Casual markers reduce AI score (contractions, lowercase starts, slang)
    casual_markers = len(re.findall(r"\b(ok|honestly|gonna|wanna|yeah|nah|lol|tbh)\b", text_lower))
    casual_markers += len(re.findall(r"\b(i'm|i've|don't|won't|can't|it's)\b", text_lower))
    casual_score = max(0.0, 0.5 - casual_markers * 0.15)

    stylometric_score = (
        0.25 * cv_score
        + 0.15 * ttr_score
        + 0.35 * phrase_score
        + 0.15 * word_len_score
        + 0.10 * casual_score
    )
    stylometric_score = max(0.0, min(1.0, stylometric_score))

    return {
        "stylometric_score": round(stylometric_score, 4),
        "phrase_score": round(phrase_score, 4),
        "metrics": {
            "cv_score": round(cv_score, 4),
            "ttr_score": round(ttr_score, 4),
            "phrase_score": round(phrase_score, 4),
            "word_len_score": round(word_len_score, 4),
            "casual_score": round(casual_score, 4),
            "ttr": round(ttr, 4),
        },
    }
