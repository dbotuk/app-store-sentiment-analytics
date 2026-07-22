from pathlib import Path
from typing import cast
from uuid import UUID

from sqlalchemy.orm import Session

from app.analysis_runs.schemas import AnalysisConfig
from app.collections.service import CollectionService
from app.core.errors import ConflictError, NotFoundError
from app.db.models import AnalysisRunModel, ReviewAnalysisJobModel, ReviewModel
from app.db.repositories import (
    AnalysisRunRepository,
    CollectionRunRepository,
    ReviewAnalysisJobRepository,
)
from app.reports.dashboard import save_dashboard_artifact
from app.review_analyses.schemas import (
    ExistingCollectionSource,
    NewCollectionSource,
    ReviewAnalysisCreateRequest,
    ReviewAnalysisCreateResponse,
    ReviewAnalysisJobResponse,
    ReviewAnalysisJobStatus,
    ReviewAnalysisSourceType,
)


class ReviewAnalysisService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.collection_runs = CollectionRunRepository(db)
        self.analysis_runs = AnalysisRunRepository(db)
        self.analysis_jobs = ReviewAnalysisJobRepository(db)

    def create_review_analysis(
        self,
        request: ReviewAnalysisCreateRequest,
    ) -> ReviewAnalysisCreateResponse:
        source = request.source
        if isinstance(source, NewCollectionSource):
            collection_run = self.collection_runs.add(
                CollectionService.build_collection_run(source.collection)
            )
            analysis_run = self.analysis_runs.add(
                self._build_analysis_run(collection_run.id, request.analysis)
            )
            analysis_job = self.analysis_jobs.add(
                ReviewAnalysisJobModel(
                    status="queued",
                    source_type="new_collection",
                    collection_run_id=collection_run.id,
                    analysis_run_id=analysis_run.id,
                )
            )
        elif isinstance(source, ExistingCollectionSource):
            existing_collection_run = self.collection_runs.get(source.collection_run_id)
            if existing_collection_run is None:
                raise NotFoundError(
                    code="COLLECTION_RUN_NOT_FOUND",
                    message=f"Collection run {source.collection_run_id} was not found.",
                )
            if existing_collection_run.status != "completed":
                raise ConflictError(
                    code="COLLECTION_RUN_NOT_READY",
                    message=(
                        f"Collection run {source.collection_run_id} has status "
                        f"{existing_collection_run.status}; expected completed."
                    ),
                )
            analysis_run = self.analysis_runs.add(
                self._build_analysis_run(existing_collection_run.id, request.analysis)
            )
            analysis_job = self.analysis_jobs.add(
                ReviewAnalysisJobModel(
                    status="queued",
                    source_type="existing_collection",
                    collection_run_id=existing_collection_run.id,
                    analysis_run_id=analysis_run.id,
                )
            )
        else:
            raise AssertionError("Unsupported review analysis source type.")

        self.db.commit()
        self.db.refresh(analysis_job)
        return ReviewAnalysisCreateResponse(
            analysis_job_id=UUID(analysis_job.id),
            status=cast(ReviewAnalysisJobStatus, analysis_job.status),
            collection_run_id=self._optional_uuid(analysis_job.collection_run_id),
            analysis_run_id=self._optional_uuid(analysis_job.analysis_run_id),
        )

    def get_review_analysis(self, analysis_job_id: UUID) -> ReviewAnalysisJobResponse:
        analysis_job = self.analysis_jobs.get(analysis_job_id)
        if analysis_job is None:
            raise NotFoundError(
                code="REVIEW_ANALYSIS_JOB_NOT_FOUND",
                message=f"Review analysis job {analysis_job_id} was not found.",
            )
        return ReviewAnalysisJobResponse(
            id=UUID(analysis_job.id),
            status=cast(ReviewAnalysisJobStatus, analysis_job.status),
            source_type=cast(ReviewAnalysisSourceType, analysis_job.source_type),
            collection_run_id=self._optional_uuid(analysis_job.collection_run_id),
            analysis_run_id=self._optional_uuid(analysis_job.analysis_run_id),
            error_message=analysis_job.error_message,
        )

    def get_metrics(self, analysis_job_id: UUID) -> dict[str, object]:
        analysis_run = self._get_analysis_run_for_job(analysis_job_id)
        return analysis_run.metrics_json or {}

    def get_sentiment_rating(self, analysis_job_id: UUID) -> dict[str, object]:
        analysis_run = self._get_analysis_run_for_job(analysis_job_id)
        return analysis_run.sentiment_rating_alignment_json or {}

    def get_keywords(self, analysis_job_id: UUID) -> dict[str, object]:
        analysis_run = self._get_analysis_run_for_job(analysis_job_id)
        return analysis_run.keywords_json or {}

    def get_insights(self, analysis_job_id: UUID) -> dict[str, object]:
        analysis_run = self._get_analysis_run_for_job(analysis_job_id)
        return analysis_run.insights_json or {}

    def list_reviews(self, analysis_job_id: UUID) -> list[ReviewModel]:
        analysis_job = self._get_analysis_job(analysis_job_id)
        if analysis_job.collection_run_id is None:
            raise NotFoundError(
                code="COLLECTION_RUN_NOT_FOUND",
                message=f"Review analysis job {analysis_job_id} has no collection run.",
            )
        return self.collection_runs.list_reviews(UUID(analysis_job.collection_run_id))

    def get_dashboard_path(self, analysis_job_id: UUID) -> Path:
        analysis_run = self._get_analysis_run_for_job(analysis_job_id)
        dashboard_path = Path(analysis_run.dashboard_path) if analysis_run.dashboard_path else None
        if dashboard_path is not None and dashboard_path.exists():
            return dashboard_path

        collection_run = self.collection_runs.get(UUID(analysis_run.collection_run_id))
        if collection_run is None:
            raise NotFoundError(
                code="COLLECTION_RUN_NOT_FOUND",
                message=f"Collection run {analysis_run.collection_run_id} was not found.",
            )
        reviews = self.collection_runs.list_reviews(UUID(collection_run.id))
        path = save_dashboard_artifact(
            analysis_run=analysis_run,
            collection_run=collection_run,
            reviews=reviews,
        )
        analysis_run.dashboard_path = path
        self.db.commit()
        return Path(path)

    @staticmethod
    def _build_analysis_run(collection_run_id: str, config: AnalysisConfig) -> AnalysisRunModel:
        return AnalysisRunModel(
            collection_run_id=collection_run_id,
            status="queued",
            sentiment_model="transformer_sentiment",
            insight_provider="openai" if config.generate_insights else "disabled",
            insight_model=config.insight_model if config.generate_insights else None,
            dashboard_enabled=config.generate_dashboard,
        )

    @staticmethod
    def _optional_uuid(value: str | None) -> UUID | None:
        if value is None:
            return None
        return UUID(value)

    def _get_analysis_run_for_job(self, analysis_job_id: UUID) -> AnalysisRunModel:
        analysis_job = self._get_analysis_job(analysis_job_id)
        if analysis_job.analysis_run_id is None:
            raise NotFoundError(
                code="ANALYSIS_RUN_NOT_FOUND",
                message=f"Review analysis job {analysis_job_id} has no analysis run.",
            )
        analysis_run = self.analysis_runs.get(UUID(analysis_job.analysis_run_id))
        if analysis_run is None:
            raise NotFoundError(
                code="ANALYSIS_RUN_NOT_FOUND",
                message=f"Analysis run {analysis_job.analysis_run_id} was not found.",
            )
        if analysis_run.status != "completed":
            raise ConflictError(
                code="ANALYSIS_RUN_NOT_READY",
                message=(
                    f"Analysis run {analysis_run.id} has status "
                    f"{analysis_run.status}; expected completed."
                ),
            )
        return analysis_run

    def _get_analysis_job(self, analysis_job_id: UUID) -> ReviewAnalysisJobModel:
        analysis_job = self.analysis_jobs.get(analysis_job_id)
        if analysis_job is None:
            raise NotFoundError(
                code="REVIEW_ANALYSIS_JOB_NOT_FOUND",
                message=f"Review analysis job {analysis_job_id} was not found.",
            )
        return analysis_job
