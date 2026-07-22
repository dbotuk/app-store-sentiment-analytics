from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.analysis_runs.schemas import (
    AnalysisMetricsResponse,
    InsightsResponse,
    KeywordAnalysisResponse,
    SentimentRatingResponse,
)
from app.collections.schemas import ReviewResponse
from app.collections.service import CollectionService
from app.db.session import get_db_session
from app.export.csv_exporter import reviews_to_csv
from app.review_analyses.runner import (
    ReviewAnalysisTaskScheduler,
    get_review_analysis_task_scheduler,
)
from app.review_analyses.schemas import (
    ReviewAnalysisCreateRequest,
    ReviewAnalysisCreateResponse,
    ReviewAnalysisJobResponse,
)
from app.review_analyses.service import ReviewAnalysisService

router = APIRouter(prefix="/api/v1/review-analyses", tags=["review analyses"])
DbSession = Annotated[Session, Depends(get_db_session)]
ReviewAnalysisScheduler = Annotated[
    ReviewAnalysisTaskScheduler,
    Depends(get_review_analysis_task_scheduler),
]


@router.post("", response_model=ReviewAnalysisCreateResponse, status_code=202)
def create_review_analysis(
    request: ReviewAnalysisCreateRequest,
    background_tasks: BackgroundTasks,
    db: DbSession,
    scheduler: ReviewAnalysisScheduler,
) -> ReviewAnalysisCreateResponse:
    response = ReviewAnalysisService(db).create_review_analysis(request)
    scheduler.schedule(background_tasks, response.analysis_job_id)
    return response


@router.get("/{analysis_job_id}", response_model=ReviewAnalysisJobResponse)
def get_review_analysis(
    analysis_job_id: UUID,
    db: DbSession,
) -> ReviewAnalysisJobResponse:
    return ReviewAnalysisService(db).get_review_analysis(analysis_job_id)


@router.get("/{analysis_job_id}/metrics", response_model=AnalysisMetricsResponse)
def get_review_analysis_metrics(
    analysis_job_id: UUID,
    db: DbSession,
) -> dict[str, object]:
    return ReviewAnalysisService(db).get_metrics(analysis_job_id)


@router.get("/{analysis_job_id}/sentiment-rating", response_model=SentimentRatingResponse)
def get_review_analysis_sentiment_rating(
    analysis_job_id: UUID,
    db: DbSession,
) -> dict[str, object]:
    return ReviewAnalysisService(db).get_sentiment_rating(analysis_job_id)


@router.get("/{analysis_job_id}/keywords", response_model=KeywordAnalysisResponse)
def get_review_analysis_keywords(
    analysis_job_id: UUID,
    db: DbSession,
) -> dict[str, object]:
    return ReviewAnalysisService(db).get_keywords(analysis_job_id)


@router.get("/{analysis_job_id}/insights", response_model=InsightsResponse)
def get_review_analysis_insights(
    analysis_job_id: UUID,
    db: DbSession,
) -> dict[str, object]:
    return ReviewAnalysisService(db).get_insights(analysis_job_id)


@router.get("/{analysis_job_id}/reviews", response_model=list[ReviewResponse])
def list_review_analysis_reviews(
    analysis_job_id: UUID,
    db: DbSession,
) -> list[ReviewResponse]:
    service = ReviewAnalysisService(db)
    return [
        CollectionService._review_to_response(review)
        for review in service.list_reviews(analysis_job_id)
    ]


@router.get("/{analysis_job_id}/reviews.csv")
def download_review_analysis_reviews_csv(
    analysis_job_id: UUID,
    db: DbSession,
) -> Response:
    reviews = ReviewAnalysisService(db).list_reviews(analysis_job_id)
    csv_content = reviews_to_csv(reviews)
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="review_analysis_{analysis_job_id}_reviews.csv"'
            )
        },
    )


@router.get("/{analysis_job_id}/dashboard.html")
def get_review_analysis_dashboard(
    analysis_job_id: UUID,
    db: DbSession,
) -> FileResponse:
    dashboard_path = ReviewAnalysisService(db).get_dashboard_path(analysis_job_id)
    return FileResponse(
        dashboard_path,
        media_type="text/html; charset=utf-8",
        filename=f"review_analysis_{analysis_job_id}_dashboard.html",
    )
