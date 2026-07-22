from typing import cast
from uuid import UUID

from sqlalchemy.orm import Session

from app.collections.schemas import (
    CollectionCreateRequest,
    CollectionCreateResponse,
    CollectionRunResponse,
    CollectionStatus,
    ReviewResponse,
    ReviewSortMode,
    SamplingStrategy,
)
from app.core.errors import NotFoundError
from app.db.models import ReviewCollectionRunModel, ReviewModel
from app.db.repositories import CollectionRunRepository


class CollectionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.collection_runs = CollectionRunRepository(db)

    @staticmethod
    def build_collection_run(request: CollectionCreateRequest) -> ReviewCollectionRunModel:
        return ReviewCollectionRunModel(
            status="queued",
            app_id=request.app_id,
            country=request.country,
            requested_limit=request.limit,
            sort=request.sort,
            sampling=request.sampling,
            random_seed=request.random_seed,
            date_from=request.date_from,
            date_to=request.date_to,
            warnings_json=[],
        )

    def create_collection_run(self, request: CollectionCreateRequest) -> CollectionCreateResponse:
        collection_run = self.collection_runs.add(self.build_collection_run(request))
        self.db.commit()
        self.db.refresh(collection_run)
        return CollectionCreateResponse(
            collection_run_id=UUID(collection_run.id),
            status=cast(CollectionStatus, collection_run.status),
        )

    def get_collection_run(self, collection_run_id: UUID) -> CollectionRunResponse:
        collection_run = self.collection_runs.get(collection_run_id)
        if collection_run is None:
            raise NotFoundError(
                code="COLLECTION_RUN_NOT_FOUND",
                message=f"Collection run {collection_run_id} was not found.",
            )
        return self._collection_run_to_response(collection_run)

    def list_reviews(self, collection_run_id: UUID) -> list[ReviewResponse]:
        return [
            self._review_to_response(review)
            for review in self.get_review_models(collection_run_id)
        ]

    def get_review_models(self, collection_run_id: UUID) -> list[ReviewModel]:
        if self.collection_runs.get(collection_run_id) is None:
            raise NotFoundError(
                code="COLLECTION_RUN_NOT_FOUND",
                message=f"Collection run {collection_run_id} was not found.",
            )
        return self.collection_runs.list_reviews(collection_run_id)

    @staticmethod
    def _collection_run_to_response(
        collection_run: ReviewCollectionRunModel,
    ) -> CollectionRunResponse:
        return CollectionRunResponse(
            id=UUID(collection_run.id),
            status=cast(CollectionStatus, collection_run.status),
            app_id=collection_run.app_id,
            country=collection_run.country,
            requested_limit=collection_run.requested_limit,
            fetched_count=collection_run.fetched_count,
            stored_count=collection_run.stored_count,
            sort=cast(ReviewSortMode, collection_run.sort),
            sampling=cast(SamplingStrategy, collection_run.sampling),
            random_seed=collection_run.random_seed,
            date_from=collection_run.date_from,
            date_to=collection_run.date_to,
            error_message=collection_run.error_message,
            warnings=collection_run.warnings_json,
        )

    @staticmethod
    def _review_to_response(review: ReviewModel) -> ReviewResponse:
        return ReviewResponse(
            id=UUID(review.id),
            collection_run_id=UUID(review.collection_run_id),
            external_review_id=review.external_review_id,
            app_id=review.app_id,
            country=review.country,
            title=review.title,
            text=review.text,
            rating=review.rating,
            author=review.author,
            app_version=review.app_version,
            review_created_at=review.review_created_at,
            clean_text=review.clean_text,
            sentiment_label=review.sentiment_label,
            sentiment_score=review.sentiment_score,
            sentiment_rating_conflict=review.sentiment_rating_conflict,
        )
