from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

AnalysisRunStatus = Literal["queued", "running", "completed", "failed"]
SentimentModel = Literal["transformer_sentiment"]
InsightProvider = Literal["openai", "disabled"]


class AnalysisConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insight_model: str | None = None
    generate_insights: bool = True
    generate_dashboard: bool = True

    @model_validator(mode="after")
    def validate_insight_model_requires_insights(self) -> "AnalysisConfig":
        if not self.generate_insights and self.insight_model is not None:
            raise ValueError("insight_model can only be set when generate_insights is true.")
        return self


class AnalysisRunResponse(BaseModel):
    id: UUID
    collection_run_id: UUID
    status: AnalysisRunStatus
    sentiment_model: SentimentModel
    insight_provider: InsightProvider
    insight_model: str | None = None
    dashboard_enabled: bool
    error_message: str | None = None


class DistributionBucket(BaseModel):
    count: int
    percentage: float


class SentimentConfidence(BaseModel):
    average: float | None = None
    min: float | None = None
    max: float | None = None


class AnalysisMetricsResponse(BaseModel):
    total_reviews: int
    average_rating: float | None
    rating_distribution: dict[str, DistributionBucket]
    sentiment_distribution: dict[str, DistributionBucket]
    sentiment_confidence: SentimentConfidence


class SentimentRatingAlignmentSummary(BaseModel):
    aligned_count: int
    conflict_count: int
    alignment_rate: float


class SentimentAlignmentBucket(BaseModel):
    aligned_count: int
    conflict_count: int
    total_count: int
    alignment_rate: float


class SentimentRatingResponse(BaseModel):
    sentiment_source: str
    alignment: SentimentRatingAlignmentSummary
    matrix: dict[str, dict[str, int]]
    per_sentiment_alignment: dict[str, SentimentAlignmentBucket]


class KeywordItemResponse(BaseModel):
    phrase: str
    count: int
    score: float


class KeywordGroupResponse(BaseModel):
    source_review_count: int
    terms: list[KeywordItemResponse] = Field(default_factory=list)


class KeywordAnalysisResponse(BaseModel):
    positive: KeywordGroupResponse
    negative: KeywordGroupResponse


class InsightStrengthResponse(BaseModel):
    area: str
    evidence: str
    impact: str
    keywords: list[str] = Field(default_factory=list)
    representative_reviews: list[str] = Field(default_factory=list)


class InsightWeaknessResponse(BaseModel):
    area: str
    priority: Literal["high", "medium", "low"]
    evidence: str
    recommendation: str
    keywords: list[str] = Field(default_factory=list)
    representative_reviews: list[str] = Field(default_factory=list)


class InsightMetadataResponse(BaseModel):
    review_count: int
    generated_from: list[str] = Field(default_factory=list)
    insight_provider: InsightProvider | None = None
    insight_model: str | None = None


class InsightsResponse(BaseModel):
    summary: str
    strengths: list[InsightStrengthResponse] = Field(default_factory=list)
    weaknesses: list[InsightWeaknessResponse] = Field(default_factory=list)
    metadata: InsightMetadataResponse


class DashboardResponse(BaseModel):
    dashboard_path: str | None = None
    dashboard_url: str | None = None
