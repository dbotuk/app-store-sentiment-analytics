import csv
from io import StringIO

from app.db.models import ReviewModel

REVIEW_CSV_COLUMNS = [
    "id",
    "collection_run_id",
    "external_review_id",
    "app_id",
    "country",
    "title",
    "text",
    "rating",
    "author",
    "app_version",
    "review_created_at",
    "clean_text",
    "model_sentiment_label",
    "model_sentiment_score",
    "sentiment_label",
    "sentiment_score",
    "sentiment_rating_conflict",
]


def reviews_to_csv(reviews: list[ReviewModel]) -> str:
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=REVIEW_CSV_COLUMNS)
    writer.writeheader()
    for review in reviews:
        writer.writerow(
            {
                "id": review.id,
                "collection_run_id": review.collection_run_id,
                "external_review_id": review.external_review_id,
                "app_id": review.app_id,
                "country": review.country,
                "title": review.title,
                "text": review.text,
                "rating": review.rating,
                "author": review.author,
                "app_version": review.app_version,
                "review_created_at": _optional_datetime(review.review_created_at),
                "clean_text": review.clean_text,
                "model_sentiment_label": review.model_sentiment_label,
                "model_sentiment_score": review.model_sentiment_score,
                "sentiment_label": review.sentiment_label,
                "sentiment_score": review.sentiment_score,
                "sentiment_rating_conflict": review.sentiment_rating_conflict,
            }
        )
    return output.getvalue()


def _optional_datetime(value: object) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)
