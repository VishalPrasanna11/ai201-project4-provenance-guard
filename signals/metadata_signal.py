import re


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\b[a-zA-Z']+\b", text.lower())


def analyze_metadata(metadata: dict) -> dict:
    """Signal 4: Metadata consistency. Returns metadata_score 0-1 (1 = suspicious/inconsistent)."""
    scores = []
    details = {}

    body_preview = metadata.get("body_preview", "")
    claimed_word_count = metadata.get("claimed_word_count")
    genre = metadata.get("genre", "").lower()
    title = metadata.get("title", "")

    actual_words = len(_tokenize(body_preview)) if body_preview else 0

    # Word count consistency
    if claimed_word_count is not None and actual_words > 0:
        # Scale preview to estimate full document (assume preview is ~20% of full)
        estimated_full = actual_words * 5
        ratio = claimed_word_count / max(estimated_full, 1)
        if ratio > 2.0:
            wc_score = min(1.0, (ratio - 1.5) / 2.0)
        elif ratio < 0.3:
            wc_score = min(1.0, (0.5 - ratio) / 0.5)
        else:
            wc_score = 0.2
        scores.append(wc_score)
        details["word_count_ratio"] = round(ratio, 2)
        details["word_count_score"] = round(wc_score, 4)

    # Genre-complexity mismatch
    if body_preview and genre:
        words = _tokenize(body_preview)
        if words:
            ttr = len(set(words)) / len(words)
            avg_word_len = sum(len(w) for w in words) / len(words)

            if genre in ("poetry", "poem"):
                # Poetry often has lower TTR due to repetition — high TTR is fine
                genre_score = 0.2 if ttr > 0.3 else 0.5
            elif genre in ("academic", "essay", "research"):
                genre_score = 0.3 if avg_word_len > 4.5 else 0.6
            elif genre in ("casual", "blog", "personal"):
                genre_score = 0.5 if avg_word_len > 6.0 else 0.2
            else:
                genre_score = 0.3

            scores.append(genre_score)
            details["genre_score"] = round(genre_score, 4)
            details["genre"] = genre

    # Title-body relevance (simple keyword overlap)
    if title and body_preview:
        title_words = set(_tokenize(title))
        body_words = set(_tokenize(body_preview))
        if title_words:
            overlap = len(title_words & body_words) / len(title_words)
            title_score = 0.5 if overlap < 0.1 else 0.2
            scores.append(title_score)
            details["title_overlap"] = round(overlap, 2)

    if not scores:
        return {"metadata_score": 0.3, "metrics": {"note": "insufficient metadata"}}

    metadata_score = sum(scores) / len(scores)
    metadata_score = max(0.0, min(1.0, metadata_score))

    return {
        "metadata_score": round(metadata_score, 4),
        "metrics": details,
    }
