from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.collections.runner import CollectionTaskScheduler, get_collection_task_scheduler
from app.db.models import Base
from app.db.session import get_db_session
from app.main import app
from app.review_analyses.runner import (
    ReviewAnalysisTaskScheduler,
    get_review_analysis_task_scheduler,
)


class NoOpCollectionTaskScheduler(CollectionTaskScheduler):
    def schedule(self, *args: object, **kwargs: object) -> None:
        return None


class NoOpReviewAnalysisTaskScheduler(ReviewAnalysisTaskScheduler):
    def schedule(self, *args: object, **kwargs: object) -> None:
        return None


def _fake_sentiment_scores(text: str) -> list[dict[str, float | str]]:
    normalized = text.lower()
    if "charged" in normalized or "refund" in normalized:
        return [
            {"label": "negative", "score": 0.92},
            {"label": "neutral", "score": 0.06},
            {"label": "positive", "score": 0.02},
        ]
    if "great lessons but expensive" in normalized:
        return [
            {"label": "neutral", "score": 0.74},
            {"label": "positive", "score": 0.16},
            {"label": "negative", "score": 0.10},
        ]
    if "great" in normalized or "love" in normalized or "useful" in normalized:
        return [
            {"label": "positive", "score": 0.91},
            {"label": "neutral", "score": 0.07},
            {"label": "negative", "score": 0.02},
        ]
    return [
        {"label": "neutral", "score": 0.80},
        {"label": "positive", "score": 0.10},
        {"label": "negative", "score": 0.10},
    ]


def _fake_sentiment_pipeline(
    inputs: str | list[str],
) -> list[dict[str, float | str]] | list[list[dict[str, float | str]]]:
    if isinstance(inputs, str):
        return _fake_sentiment_scores(inputs)
    return [_fake_sentiment_scores(text) for text in inputs]


@pytest.fixture(autouse=True)
def fake_transformer_sentiment(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    from app.nlp import sentiment

    sentiment.clear_transformer_pipeline_cache()
    monkeypatch.setattr(sentiment, "_get_transformer_pipeline", lambda: _fake_sentiment_pipeline)
    try:
        yield
    finally:
        sentiment.clear_transformer_pipeline_cache()


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db_session() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_collection_task_scheduler] = NoOpCollectionTaskScheduler
    app.dependency_overrides[get_review_analysis_task_scheduler] = NoOpReviewAnalysisTaskScheduler
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
