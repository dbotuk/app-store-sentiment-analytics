import logging
from datetime import date
from typing import Protocol
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.collectors.app_store_client import AppStoreClient, AppStoreClientError, CollectedReview
from app.collectors.review_sampler import sample_reviews
from app.core.config import settings
from app.db.models import ReviewCollectionRunModel, ReviewModel, utc_now
from app.db.repositories import CollectionRunRepository
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


class ReviewCollector(Protocol):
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
        pass


class CollectionRunner:
    def __init__(self, db: Session, collector: ReviewCollector | None = None) -> None:
        self.db = db
        self.collector = collector or AppStoreClient()
        self.collection_runs = CollectionRunRepository(db)

    def run(self, collection_run_id: UUID) -> None:
        collection_run = self.collection_runs.get(collection_run_id)
        if collection_run is None:
            logger.warning("Collection run %s was not found.", collection_run_id)
            return
        if collection_run.status == "completed":
            logger.info("Collection run %s is already completed.", collection_run_id)
            return

        self._mark_running(collection_run)
        try:
            fetched_reviews = self.collector.fetch_reviews(
                app_id=collection_run.app_id,
                country=collection_run.country,
                sort=collection_run.sort,
                max_pages=settings.app_store_max_pages,
                date_from=collection_run.date_from,
                date_to=collection_run.date_to,
            )
            if not fetched_reviews:
                self._mark_failed(collection_run, "No App Store reviews were found.")
                return

            sampled_reviews = sample_reviews(
                fetched_reviews,
                strategy=collection_run.sampling,
                limit=collection_run.requested_limit,
                random_seed=collection_run.random_seed,
            )
            self._store_reviews(collection_run, sampled_reviews)
            self._mark_completed(
                collection_run,
                fetched_count=len(fetched_reviews),
                stored_count=len(sampled_reviews),
            )
        except (AppStoreClientError, ValueError) as exc:
            self._mark_failed(collection_run, str(exc))
        except Exception as exc:
            logger.exception("Unexpected collection failure for run %s.", collection_run.id)
            self._mark_failed(collection_run, f"Unexpected collection failure: {exc}")

    def _mark_running(self, collection_run: ReviewCollectionRunModel) -> None:
        collection_run.status = "running"
        collection_run.started_at = utc_now()
        collection_run.error_message = None
        self.db.commit()

    def _mark_completed(
        self,
        collection_run: ReviewCollectionRunModel,
        *,
        fetched_count: int,
        stored_count: int,
    ) -> None:
        warnings = list(collection_run.warnings_json)
        if stored_count < collection_run.requested_limit:
            warnings.append(
                f"Only {stored_count} reviews were stored; "
                f"requested {collection_run.requested_limit}."
            )

        collection_run.status = "completed"
        collection_run.fetched_count = fetched_count
        collection_run.stored_count = stored_count
        collection_run.warnings_json = warnings
        collection_run.completed_at = utc_now()
        self.db.commit()

    def _mark_failed(self, collection_run: ReviewCollectionRunModel, message: str) -> None:
        collection_run.status = "failed"
        collection_run.error_message = message
        collection_run.completed_at = utc_now()
        self.db.commit()

    def _store_reviews(
        self,
        collection_run: ReviewCollectionRunModel,
        reviews: list[CollectedReview],
    ) -> None:
        self.db.add_all(
            [
                ReviewModel(
                    collection_run_id=collection_run.id,
                    external_review_id=review.external_review_id,
                    app_id=review.app_id,
                    country=review.country,
                    title=review.title,
                    text=review.text,
                    rating=review.rating,
                    author=review.author,
                    app_version=review.app_version,
                    review_created_at=review.review_created_at,
                    raw_json=review.raw,
                )
                for review in reviews
            ]
        )
        self.db.flush()


def run_collection_task(collection_run_id: UUID) -> None:
    with SessionLocal() as db:
        CollectionRunner(db).run(collection_run_id)


class CollectionTaskScheduler:
    def schedule(self, background_tasks: BackgroundTasks, collection_run_id: UUID) -> None:
        background_tasks.add_task(run_collection_task, collection_run_id)


def get_collection_task_scheduler() -> CollectionTaskScheduler:
    return CollectionTaskScheduler()
