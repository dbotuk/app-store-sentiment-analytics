from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

CollectionStatus = Literal["queued", "running", "completed", "failed"]
ReviewSortMode = Literal["mostRecent", "mostHelpful"]
SamplingStrategy = Literal["LATEST", "RANDOM", "BALANCED"]


class CollectionCreateRequest(BaseModel):
    app_id: str = Field(min_length=1)
    country: str = Field(default="us", min_length=2, max_length=2)
    limit: int = Field(default=100, ge=1, le=100)
    sort: ReviewSortMode = "mostRecent"
    sampling: SamplingStrategy = "RANDOM"
    random_seed: int | None = Field(default=None, ge=0)
    date_from: date | None = None
    date_to: date | None = None

    @field_validator("app_id")
    @classmethod
    def normalize_app_id(cls, value: str) -> str:
        return value.strip()

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def validate_date_range(self) -> "CollectionCreateRequest":
        if self.date_from is not None and self.date_to is not None:
            if self.date_from > self.date_to:
                raise ValueError("date_from must be earlier than or equal to date_to.")
        return self


class CollectionCreateResponse(BaseModel):
    collection_run_id: UUID
    status: CollectionStatus


class CollectionRunResponse(BaseModel):
    id: UUID
    status: CollectionStatus
    app_id: str
    country: str
    requested_limit: int
    fetched_count: int | None = None
    stored_count: int | None = None
    sort: ReviewSortMode
    sampling: SamplingStrategy
    random_seed: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    error_message: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ReviewResponse(BaseModel):
    id: UUID
    collection_run_id: UUID
    external_review_id: str | None = None
    app_id: str
    country: str
    title: str | None = None
    text: str
    rating: int
    author: str | None = None
    app_version: str | None = None
    review_created_at: datetime | None = None
    clean_text: str | None = None
    sentiment_label: str | None = None
    sentiment_score: float | None = None
    sentiment_rating_conflict: bool | None = None
