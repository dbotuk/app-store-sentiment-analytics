import csv
from io import StringIO

from app.db.models import ReviewModel
from app.export.csv_exporter import reviews_to_csv


def test_reviews_to_csv_exports_stable_columns() -> None:
    csv_content = reviews_to_csv(
        [
            ReviewModel(
                id="review-1",
                collection_run_id="collection-1",
                external_review_id="external-1",
                app_id="570060128",
                country="us",
                title="Great",
                text="Great app.",
                rating=5,
                author="Reviewer",
                app_version="1.0.0",
                clean_text="great app",
                sentiment_label="positive",
                sentiment_score=0.75,
                sentiment_rating_conflict=False,
            )
        ]
    )

    rows = list(csv.DictReader(StringIO(csv_content)))
    assert len(rows) == 1
    assert rows[0]["id"] == "review-1"
    assert rows[0]["title"] == "Great"
    assert rows[0]["text"] == "Great app."
    assert rows[0]["rating"] == "5"
    assert rows[0]["sentiment_label"] == "positive"

