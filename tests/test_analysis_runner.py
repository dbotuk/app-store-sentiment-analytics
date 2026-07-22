from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.analysis_runs.runner import AnalysisRunner
from app.core.config import settings
from app.db.models import AnalysisRunModel, ReviewCollectionRunModel, ReviewModel


def test_analysis_runner_calculates_metrics_and_sentiment_rating(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_insights(**kwargs: object) -> dict[str, object]:
        return {
            "summary": "Users like the app, but billing needs attention.",
            "strengths": [
                {
                    "area": "Product value",
                    "evidence": "Positive reviews mention useful.",
                    "impact": "This supports rating strength.",
                    "keywords": ["useful"],
                    "representative_reviews": ["I love this simple and useful app."],
                }
            ],
            "weaknesses": [
                {
                    "area": "Billing clarity",
                    "priority": "high",
                    "evidence": "Negative reviews mention refund.",
                    "recommendation": "Clarify refund and charge flows.",
                    "keywords": ["refund"],
                    "representative_reviews": ["I was charged and need a refund."],
                }
            ],
            "metadata": {
                "review_count": 3,
                "generated_from": ["openai_gpt_insights"],
                "insight_provider": "openai",
                "insight_model": "gpt-test",
            },
        }

    monkeypatch.setattr(
        "app.analysis_runs.runner.generate_insights",
        fake_insights,
    )
    collection_run = ReviewCollectionRunModel(
        status="completed",
        app_id="570060128",
        country="us",
        requested_limit=3,
        fetched_count=3,
        stored_count=3,
        sort="mostRecent",
        sampling="LATEST",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)
    db_session.add_all(
        [
            ReviewModel(
                collection_run_id=collection_run.id,
                app_id="570060128",
                country="us",
                title="Great app",
                text="I love this simple and useful app.",
                rating=5,
            ),
            ReviewModel(
                collection_run_id=collection_run.id,
                app_id="570060128",
                country="us",
                title="Bad billing",
                text="I was charged and need a refund.",
                rating=1,
            ),
            ReviewModel(
                collection_run_id=collection_run.id,
                app_id="570060128",
                country="us",
                title="Mixed",
                text="Great lessons but expensive subscription.",
                rating=5,
            ),
        ]
    )
    analysis_run = AnalysisRunModel(
        collection_run_id=collection_run.id,
        status="queued",
        sentiment_model="transformer_sentiment",
        insight_model="gpt-test",
        dashboard_enabled=False,
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)

    AnalysisRunner(db_session).run(UUID(analysis_run.id))

    db_session.refresh(analysis_run)
    assert analysis_run.status == "completed"
    assert analysis_run.metrics_json is not None
    assert analysis_run.metrics_json["total_reviews"] == 3
    assert analysis_run.metrics_json["average_rating"] == 3.67
    assert analysis_run.sentiment_rating_alignment_json is not None
    assert analysis_run.sentiment_rating_alignment_json["alignment"]["conflict_count"] == 1
    assert analysis_run.sentiment_rating_alignment_json["per_sentiment_alignment"] == {
        "positive": {
            "aligned_count": 1,
            "conflict_count": 0,
            "total_count": 1,
            "alignment_rate": 100.0,
        },
        "neutral": {
            "aligned_count": 0,
            "conflict_count": 1,
            "total_count": 1,
            "alignment_rate": 0.0,
        },
        "negative": {
            "aligned_count": 1,
            "conflict_count": 0,
            "total_count": 1,
            "alignment_rate": 100.0,
        },
    }
    assert analysis_run.keywords_json is not None
    assert analysis_run.keywords_json["positive"]["source_review_count"] == 1
    assert analysis_run.keywords_json["negative"]["source_review_count"] == 1
    assert analysis_run.insights_json is not None
    assert analysis_run.insight_provider == "openai"
    assert analysis_run.insights_json["metadata"]["review_count"] == 3
    assert analysis_run.insights_json["weaknesses"]

    reviews = db_session.query(ReviewModel).order_by(ReviewModel.title).all()
    assert all(review.clean_text for review in reviews)
    mixed_review = next(review for review in reviews if review.title == "Mixed")
    assert mixed_review.model_sentiment_label == "neutral"
    assert mixed_review.sentiment_label == "neutral"
    assert mixed_review.sentiment_rating_conflict is True


def test_analysis_runner_fails_insights_without_api_key(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", None)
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
            title="Great app",
            text="I love this useful app.",
            rating=5,
        )
    )
    analysis_run = AnalysisRunModel(
        collection_run_id=collection_run.id,
        status="queued",
        sentiment_model="transformer_sentiment",
        insight_provider="openai",
        dashboard_enabled=False,
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)

    AnalysisRunner(db_session).run(UUID(analysis_run.id))

    db_session.refresh(analysis_run)
    assert analysis_run.status == "failed"
    assert analysis_run.insights_json is None
    assert analysis_run.error_message is not None
    assert "OPENAI_API_KEY is required" in analysis_run.error_message


def test_analysis_runner_skips_openai_when_insights_are_disabled(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_if_called(**kwargs: object) -> dict[str, object]:
        raise AssertionError("OpenAI insights should not be generated.")

    monkeypatch.setattr("app.analysis_runs.runner.generate_insights", fail_if_called)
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
            title="Great app",
            text="I love this useful app.",
            rating=5,
        )
    )
    analysis_run = AnalysisRunModel(
        collection_run_id=collection_run.id,
        status="queued",
        sentiment_model="transformer_sentiment",
        insight_provider="disabled",
        dashboard_enabled=False,
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)

    AnalysisRunner(db_session).run(UUID(analysis_run.id))

    db_session.refresh(analysis_run)
    assert analysis_run.status == "completed"
    assert analysis_run.metrics_json is not None
    assert analysis_run.keywords_json is not None
    assert analysis_run.insight_provider == "disabled"
    assert analysis_run.insights_json is not None
    assert analysis_run.insights_json["summary"] == (
        "Insights generation was disabled for this analysis run."
    )
    assert analysis_run.insights_json["metadata"]["insight_provider"] == "disabled"
