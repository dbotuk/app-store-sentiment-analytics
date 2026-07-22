from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.analysis_runs.schemas import AnalysisConfig
from app.collections.schemas import CollectionCreateRequest

ReviewAnalysisJobStatus = Literal["queued", "collecting", "analyzing", "completed", "failed"]
ReviewAnalysisSourceType = Literal["new_collection", "existing_collection"]


class NewCollectionSource(BaseModel):
    type: Literal["new_collection"]
    collection: CollectionCreateRequest


class ExistingCollectionSource(BaseModel):
    type: Literal["existing_collection"]
    collection_run_id: UUID


ReviewAnalysisSource = Annotated[
    NewCollectionSource | ExistingCollectionSource,
    Field(discriminator="type"),
]


class ReviewAnalysisCreateRequest(BaseModel):
    source: ReviewAnalysisSource
    analysis: AnalysisConfig = Field(default_factory=AnalysisConfig)


class ReviewAnalysisCreateResponse(BaseModel):
    analysis_job_id: UUID
    status: ReviewAnalysisJobStatus
    collection_run_id: UUID | None = None
    analysis_run_id: UUID | None = None


class ReviewAnalysisJobResponse(BaseModel):
    id: UUID
    status: ReviewAnalysisJobStatus
    source_type: ReviewAnalysisSourceType
    collection_run_id: UUID | None = None
    analysis_run_id: UUID | None = None
    error_message: str | None = None

