from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRunModel,
    ReviewAnalysisJobModel,
    ReviewCollectionRunModel,
    ReviewModel,
)


class CollectionRunRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, collection_run: ReviewCollectionRunModel) -> ReviewCollectionRunModel:
        self.db.add(collection_run)
        self.db.flush()
        return collection_run

    def get(self, collection_run_id: UUID) -> ReviewCollectionRunModel | None:
        return self.db.get(ReviewCollectionRunModel, str(collection_run_id))

    def list_reviews(self, collection_run_id: UUID) -> list[ReviewModel]:
        statement = select(ReviewModel).where(
            ReviewModel.collection_run_id == str(collection_run_id)
        )
        return list(self.db.scalars(statement).all())


class AnalysisRunRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, analysis_run: AnalysisRunModel) -> AnalysisRunModel:
        self.db.add(analysis_run)
        self.db.flush()
        return analysis_run

    def get(self, analysis_run_id: UUID) -> AnalysisRunModel | None:
        return self.db.get(AnalysisRunModel, str(analysis_run_id))


class ReviewAnalysisJobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, analysis_job: ReviewAnalysisJobModel) -> ReviewAnalysisJobModel:
        self.db.add(analysis_job)
        self.db.flush()
        return analysis_job

    def get(self, analysis_job_id: UUID) -> ReviewAnalysisJobModel | None:
        return self.db.get(ReviewAnalysisJobModel, str(analysis_job_id))
