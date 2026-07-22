from datetime import date, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.collections.runner import CollectionRunner
from app.collectors.app_store_client import CollectedReview
from app.db.models import ReviewCollectionRunModel, ReviewModel


class FakeCollector:
    def __init__(self, reviews: list[CollectedReview]) -> None:
        self.reviews = reviews
        self.date_from: date | None = None
        self.date_to: date | None = None

    def fetch_reviews(
        self,
        *,
        app_id: str,
        country: str,
        sort: str,
        max_pages: int,
        date_from: date | None,
        date_to: date | None,
    ) -> list[CollectedReview]:
        self.date_from = date_from
        self.date_to = date_to
        return self.reviews


def _review(
    review_id: str,
    rating: int,
    review_created_at: datetime | None = None,
) -> CollectedReview:
    return CollectedReview(
        external_review_id=review_id,
        app_id="570060128",
        country="us",
        title=f"Title {review_id}",
        text=f"Text {review_id}",
        rating=rating,
        author="Reviewer",
        app_version="1.0.0",
        review_created_at=review_created_at,
        raw={"id": {"label": review_id}},
    )


def test_collection_runner_stores_sampled_reviews(db_session: Session) -> None:
    collection_run = ReviewCollectionRunModel(
        status="queued",
        app_id="570060128",
        country="us",
        requested_limit=2,
        sort="mostRecent",
        sampling="LATEST",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)

    runner = CollectionRunner(
        db_session,
        collector=FakeCollector([_review("1", 5), _review("2", 4), _review("3", 3)]),
    )

    runner.run(UUID(collection_run.id))

    db_session.refresh(collection_run)
    stored_reviews = db_session.query(ReviewModel).all()
    assert collection_run.status == "completed"
    assert collection_run.fetched_count == 3
    assert collection_run.stored_count == 2
    assert [review.external_review_id for review in stored_reviews] == ["1", "2"]


def test_collection_runner_marks_empty_collection_as_failed(db_session: Session) -> None:
    collection_run = ReviewCollectionRunModel(
        status="queued",
        app_id="570060128",
        country="us",
        requested_limit=2,
        sort="mostRecent",
        sampling="LATEST",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)

    runner = CollectionRunner(db_session, collector=FakeCollector([]))

    runner.run(UUID(collection_run.id))

    db_session.refresh(collection_run)
    assert collection_run.status == "failed"
    assert collection_run.error_message == "No App Store reviews were found."


def test_collection_runner_passes_date_range_to_collector(db_session: Session) -> None:
    collection_run = ReviewCollectionRunModel(
        status="queued",
        app_id="570060128",
        country="us",
        requested_limit=1,
        sort="mostRecent",
        sampling="LATEST",
        date_from=date(2026, 1, 10),
        date_to=date(2026, 1, 20),
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)

    collector = FakeCollector([_review("inside", 5)])
    runner = CollectionRunner(
        db_session,
        collector=collector,
    )

    runner.run(UUID(collection_run.id))

    db_session.refresh(collection_run)
    stored_reviews = db_session.query(ReviewModel).all()
    assert collection_run.status == "completed"
    assert collection_run.fetched_count == 1
    assert collection_run.stored_count == 1
    assert collection_run.warnings_json == []
    assert collector.date_from == date(2026, 1, 10)
    assert collector.date_to == date(2026, 1, 20)
    assert stored_reviews[0].external_review_id == "inside"
