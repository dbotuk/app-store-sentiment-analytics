from typing import Any

from app.db.models import ReviewModel
from app.nlp.sentiment import is_sentiment_aligned_with_rating

_SENTIMENT_LABELS = ("positive", "neutral", "negative")


def compare_sentiment_with_rating(reviews: list[ReviewModel]) -> dict[str, Any]:
    matrix = {
        str(rating): {"positive": 0, "neutral": 0, "negative": 0}
        for rating in range(1, 6)
    }
    per_sentiment_counts = {
        label: {"aligned_count": 0, "conflict_count": 0, "total_count": 0}
        for label in _SENTIMENT_LABELS
    }
    aligned_count = 0

    for review in reviews:
        label = review.sentiment_label or review.model_sentiment_label or "neutral"
        if label not in per_sentiment_counts:
            label = "neutral"
        matrix[str(review.rating)][label] += 1
        per_sentiment_counts[label]["total_count"] += 1
        is_aligned = is_sentiment_aligned_with_rating(
            rating=review.rating,
            sentiment_label=label,
        )
        if is_aligned:
            aligned_count += 1
            per_sentiment_counts[label]["aligned_count"] += 1
        else:
            per_sentiment_counts[label]["conflict_count"] += 1

    total = len(reviews)
    conflict_count = total - aligned_count
    return {
        "sentiment_source": "sentiment_label",
        "alignment": {
            "aligned_count": aligned_count,
            "conflict_count": conflict_count,
            "alignment_rate": _percentage(aligned_count, total),
        },
        "matrix": matrix,
        "per_sentiment_alignment": {
            label: {
                **counts,
                "alignment_rate": _percentage(counts["aligned_count"], counts["total_count"]),
            }
            for label, counts in per_sentiment_counts.items()
        },
    }


def _percentage(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round(count / total * 100, 2)
