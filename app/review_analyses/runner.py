import logging
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.analysis_runs.runner import AnalysisRunner
from app.collections.runner import CollectionRunner
from app.db.models import ReviewAnalysisJobModel, utc_now
from app.db.repositories import (
    AnalysisRunRepository,
    CollectionRunRepository,
    ReviewAnalysisJobRepository,
)
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


class ReviewAnalysisRunner:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.analysis_jobs = ReviewAnalysisJobRepository(db)
        self.analysis_runs = AnalysisRunRepository(db)
        self.collection_runs = CollectionRunRepository(db)

    def run(self, analysis_job_id: UUID) -> None:
        analysis_job = self.analysis_jobs.get(analysis_job_id)
        if analysis_job is None:
            logger.warning("Review analysis job %s was not found.", analysis_job_id)
            return
        if analysis_job.status == "completed":
            logger.info("Review analysis job %s is already completed.", analysis_job_id)
            return
        if analysis_job.collection_run_id is None or analysis_job.analysis_run_id is None:
            self._mark_job_failed(analysis_job, "Analysis job is missing child run ids.")
            return

        try:
            if analysis_job.source_type == "new_collection":
                self._mark_job_collecting(analysis_job)
                CollectionRunner(self.db).run(UUID(analysis_job.collection_run_id))

            collection_run = self.collection_runs.get(UUID(analysis_job.collection_run_id))
            if collection_run is None or collection_run.status != "completed":
                message = "Collection run did not complete successfully."
                self._mark_analysis_failed(UUID(analysis_job.analysis_run_id), message)
                self._mark_job_failed(analysis_job, message)
                return

            self._mark_job_analyzing(analysis_job)
            AnalysisRunner(self.db).run(UUID(analysis_job.analysis_run_id))
            analysis_run = self.analysis_runs.get(UUID(analysis_job.analysis_run_id))
            if analysis_run is not None and analysis_run.status == "completed":
                self._mark_job_completed(analysis_job)
                return

            error_message = (
                analysis_run.error_message
                if analysis_run is not None
                else None
            )
            self._mark_job_failed(analysis_job, error_message or "Analysis run failed.")
        except Exception as exc:
            logger.exception("Unexpected review analysis job failure for job %s.", analysis_job.id)
            self._mark_job_failed(analysis_job, f"Unexpected review analysis failure: {exc}")

    def _mark_job_collecting(self, analysis_job: ReviewAnalysisJobModel) -> None:
        analysis_job.status = "collecting"
        analysis_job.started_at = analysis_job.started_at or utc_now()
        analysis_job.error_message = None
        self.db.commit()

    def _mark_job_analyzing(self, analysis_job: ReviewAnalysisJobModel) -> None:
        analysis_job.status = "analyzing"
        analysis_job.started_at = analysis_job.started_at or utc_now()
        analysis_job.error_message = None
        self.db.commit()

    def _mark_job_completed(self, analysis_job: ReviewAnalysisJobModel) -> None:
        analysis_job.status = "completed"
        analysis_job.completed_at = utc_now()
        self.db.commit()

    def _mark_job_failed(self, analysis_job: ReviewAnalysisJobModel, message: str) -> None:
        analysis_job.status = "failed"
        analysis_job.error_message = message
        analysis_job.completed_at = utc_now()
        self.db.commit()

    def _mark_analysis_failed(self, analysis_run_id: UUID, message: str) -> None:
        analysis_run = self.analysis_runs.get(analysis_run_id)
        if analysis_run is None:
            return
        analysis_run.status = "failed"
        analysis_run.error_message = message
        analysis_run.completed_at = utc_now()
        self.db.commit()


def run_review_analysis_task(analysis_job_id: UUID) -> None:
    with SessionLocal() as db:
        ReviewAnalysisRunner(db).run(analysis_job_id)


class ReviewAnalysisTaskScheduler:
    def schedule(self, background_tasks: BackgroundTasks, analysis_job_id: UUID) -> None:
        background_tasks.add_task(run_review_analysis_task, analysis_job_id)


def get_review_analysis_task_scheduler() -> ReviewAnalysisTaskScheduler:
    return ReviewAnalysisTaskScheduler()
