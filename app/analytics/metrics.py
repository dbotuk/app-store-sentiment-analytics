from typing import Any

from app.db.models import ReviewModel

SentimentLabel = str


def calculate_metrics(reviews: list[ReviewModel]) -> dict[str, Any]:
    return {
        "total_reviews": len(reviews),
        "average_rating": calculate_average_rating(reviews),
        "rating_distribution": calculate_rating_distribution(reviews),
        "sentiment_distribution": calculate_sentiment_distribution(reviews),
        "sentiment_confidence": calculate_sentiment_confidence(reviews),
    }


def calculate_average_rating(reviews: list[ReviewModel]) -> float | None:
    if not reviews:
        return None
    return round(sum(review.rating for review in reviews) / len(reviews), 2)


def calculate_rating_distribution(reviews: list[ReviewModel]) -> dict[str, dict[str, float | int]]:
    total = len(reviews)
    distribution: dict[str, dict[str, float | int]] = {}
    for rating in range(1, 6):
        count = sum(1 for review in reviews if review.rating == rating)
        distribution[str(rating)] = {
            "count": count,
            "percentage": _percentage(count, total),
        }
    return distribution


def calculate_sentiment_distribution(
    reviews: list[ReviewModel],
) -> dict[str, dict[str, float | int]]:
    total = len(reviews)
    distribution: dict[str, dict[str, float | int]] = {}
    for label in ["positive", "neutral", "negative"]:
        count = sum(1 for review in reviews if review.sentiment_label == label)
        distribution[label] = {
            "count": count,
            "percentage": _percentage(count, total),
        }
    return distribution


def calculate_sentiment_confidence(reviews: list[ReviewModel]) -> dict[str, float | None]:
    scores = [
        review.sentiment_score
        for review in reviews
        if review.sentiment_score is not None
    ]
    if not scores:
        return {
            "average": None,
            "min": None,
            "max": None,
        }
    return {
        "average": round(sum(scores) / len(scores), 3),
        "min": round(min(scores), 3),
        "max": round(max(scores), 3),
    }


def _percentage(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round(count / total * 100, 2)
