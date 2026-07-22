from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.collections.runner import CollectionTaskScheduler, get_collection_task_scheduler
from app.collections.schemas import (
    CollectionCreateRequest,
    CollectionCreateResponse,
    CollectionRunResponse,
    ReviewResponse,
)
from app.collections.service import CollectionService
from app.db.session import get_db_session
from app.export.csv_exporter import reviews_to_csv

router = APIRouter(prefix="/api/v1/collections", tags=["collections"])
DbSession = Annotated[Session, Depends(get_db_session)]
CollectionScheduler = Annotated[
    CollectionTaskScheduler,
    Depends(get_collection_task_scheduler),
]


@router.post("", response_model=CollectionCreateResponse, status_code=202)
def create_collection_run(
    request: CollectionCreateRequest,
    background_tasks: BackgroundTasks,
    db: DbSession,
    scheduler: CollectionScheduler,
) -> CollectionCreateResponse:
    response = CollectionService(db).create_collection_run(request)
    scheduler.schedule(background_tasks, response.collection_run_id)
    return response


@router.get("/{collection_run_id}", response_model=CollectionRunResponse)
def get_collection_run(
    collection_run_id: UUID,
    db: DbSession,
) -> CollectionRunResponse:
    return CollectionService(db).get_collection_run(collection_run_id)


@router.get("/{collection_run_id}/reviews", response_model=list[ReviewResponse])
def list_collection_reviews(
    collection_run_id: UUID,
    db: DbSession,
) -> list[ReviewResponse]:
    return CollectionService(db).list_reviews(collection_run_id)


@router.get("/{collection_run_id}/reviews.csv")
def download_collection_reviews_csv(
    collection_run_id: UUID,
    db: DbSession,
) -> Response:
    reviews = CollectionService(db).get_review_models(collection_run_id)
    csv_content = reviews_to_csv(reviews)
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="collection_{collection_run_id}_reviews.csv"'
            )
        },
    )
