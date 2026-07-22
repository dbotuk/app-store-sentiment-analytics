from datetime import date
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.collections.runner import ReviewCollector
from app.collectors.app_store_client import CollectedReview
from app.db.models import (
    AnalysisRunModel,
    ReviewAnalysisJobModel,
    ReviewCollectionRunModel,
    ReviewModel,
)
from app.review_analyses.runner import ReviewAnalysisRunner


class FakeCollector:
    def fetch_reviews(
        self,
        *,
        app_id: str,
        country: str,
        sort: str,
        max_pages: int,
        date_from: date | None,
        date_to: date | None,
    ) -> list[CollectedReview]:
        return [
            CollectedReview(
                external_review_id="1",
                app_id=app_id,
                country=country,
                title="Great",
                text="Great and useful app.",
                rating=5,
                author=None,
                app_version=None,
                review_created_at=None,
                raw={},
            )
        ]


def test_review_analysis_runner_runs_existing_collection_analysis(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.analysis_runs.runner.generate_insights",
        lambda **kwargs: {
            "summary": "OpenAI summary.",
            "strengths": [],
            "weaknesses": [],
            "metadata": {
                "review_count": 1,
                "generated_from": ["openai_gpt_insights"],
                "insight_provider": "openai",
                "insight_model": None,
            },
        },
    )
    collection_run = ReviewCollectionRunModel(
        status="completed",
        app_id="570060128",
        country="us",
        requested_limit=1,
        fetched_count=1,
        stored_count=1,
        sort="mostRecent",
        sampling="LATEST",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)
    db_session.add(
        ReviewModel(
            collection_run_id=collection_run.id,
            app_id="570060128",
            country="us",
            title="Great",
            text="Great and useful app.",
            rating=5,
        )
    )
    analysis_run = AnalysisRunModel(
        collection_run_id=collection_run.id,
        status="queued",
        sentiment_model="transformer_sentiment",
        dashboard_enabled=False,
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)
    analysis_job = ReviewAnalysisJobModel(
        status="queued",
        source_type="existing_collection",
        collection_run_id=collection_run.id,
        analysis_run_id=analysis_run.id,
    )
    db_session.add(analysis_job)
    db_session.commit()
    db_session.refresh(analysis_job)

    ReviewAnalysisRunner(db_session).run(UUID(analysis_job.id))

    db_session.refresh(analysis_job)
    db_session.refresh(analysis_run)
    assert analysis_job.status == "completed"
    assert analysis_run.status == "completed"
    assert analysis_run.insight_provider == "openai"
    assert analysis_run.metrics_json is not None
    assert analysis_run.metrics_json["total_reviews"] == 1


def test_review_analysis_runner_fails_existing_collection_without_reviews(
    db_session: Session,
) -> None:
    collection_run = ReviewCollectionRunModel(
        status="completed",
        app_id="570060128",
        country="us",
        requested_limit=1,
        fetched_count=1,
        stored_count=1,
        sort="mostRecent",
        sampling="LATEST",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)
    analysis_run = AnalysisRunModel(
        collection_run_id=collection_run.id,
        status="queued",
        sentiment_model="transformer_sentiment",
        dashboard_enabled=False,
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)
    analysis_job = ReviewAnalysisJobModel(
        status="queued",
        source_type="existing_collection",
        collection_run_id=collection_run.id,
        analysis_run_id=analysis_run.id,
    )
    db_session.add(analysis_job)
    db_session.commit()
    db_session.refresh(analysis_job)

    ReviewAnalysisRunner(db_session).run(UUID(analysis_job.id))

    db_session.refresh(analysis_job)
    db_session.refresh(analysis_run)
    assert analysis_job.status == "failed"
    assert analysis_run.status == "failed"
    assert analysis_run.error_message == "Collection run has no stored reviews."


def test_fake_collector_conforms_to_protocol() -> None:
    collector: ReviewCollector = FakeCollector()
    reviews = collector.fetch_reviews(
        app_id="570060128",
        country="us",
        sort="mostRecent",
        max_pages=1,
        date_from=None,
        date_to=None,
    )

    assert len(reviews) == 1
