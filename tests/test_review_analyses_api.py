from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRunModel,
    ReviewAnalysisJobModel,
    ReviewCollectionRunModel,
    ReviewModel,
)


def test_create_review_analysis_with_new_collection_source(client: TestClient) -> None:
    response = client.post(
        "/api/v1/review-analyses",
        json={
            "source": {
                "type": "new_collection",
                "collection": {
                    "app_id": "570060128",
                    "country": "us",
                    "limit": 100,
                },
            },
            "analysis": {
                "generate_dashboard": True,
            },
        },
    )

    assert response.status_code == 202
    created = response.json()
    analysis_job_id = UUID(created["analysis_job_id"])
    assert created["status"] == "queued"
    assert UUID(created["collection_run_id"])
    assert UUID(created["analysis_run_id"])

    get_response = client.get(f"/api/v1/review-analyses/{analysis_job_id}")

    assert get_response.status_code == 200
    analysis_job = get_response.json()
    assert analysis_job["id"] == str(analysis_job_id)
    assert analysis_job["source_type"] == "new_collection"
    assert UUID(analysis_job["analysis_run_id"])


def test_create_review_analysis_with_completed_existing_collection(
    client: TestClient,
    db_session: Session,
) -> None:
    collection_run = ReviewCollectionRunModel(
        status="completed",
        app_id="570060128",
        country="us",
        requested_limit=100,
        fetched_count=100,
        stored_count=100,
        sort="mostRecent",
        sampling="RANDOM",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)

    response = client.post(
        "/api/v1/review-analyses",
        json={
            "source": {
                "type": "existing_collection",
                "collection_run_id": collection_run.id,
            },
            "analysis": {
                "generate_dashboard": False,
                "insight_model": "gpt-test",
            },
        },
    )

    assert response.status_code == 202
    created = response.json()
    assert created["status"] == "queued"
    assert created["collection_run_id"] == collection_run.id
    assert UUID(created["analysis_run_id"])
    analysis_run = db_session.get(AnalysisRunModel, created["analysis_run_id"])
    assert analysis_run is not None
    assert analysis_run.sentiment_model == "transformer_sentiment"
    assert analysis_run.insight_provider == "openai"
    assert analysis_run.insight_model == "gpt-test"


def test_create_review_analysis_can_disable_insights(
    client: TestClient,
    db_session: Session,
) -> None:
    collection_run = ReviewCollectionRunModel(
        status="completed",
        app_id="570060128",
        country="us",
        requested_limit=100,
        fetched_count=100,
        stored_count=100,
        sort="mostRecent",
        sampling="RANDOM",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)

    response = client.post(
        "/api/v1/review-analyses",
        json={
            "source": {
                "type": "existing_collection",
                "collection_run_id": collection_run.id,
            },
            "analysis": {
                "generate_insights": False,
                "generate_dashboard": False,
            },
        },
    )

    assert response.status_code == 202
    created = response.json()
    analysis_run = db_session.get(AnalysisRunModel, created["analysis_run_id"])
    assert analysis_run is not None
    assert analysis_run.insight_provider == "disabled"
    assert analysis_run.insight_model is None


def test_create_review_analysis_with_queued_existing_collection_fails(
    client: TestClient,
    db_session: Session,
) -> None:
    collection_run = ReviewCollectionRunModel(
        status="queued",
        app_id="570060128",
        country="us",
        requested_limit=100,
        sort="mostRecent",
        sampling="RANDOM",
        warnings_json=[],
    )
    db_session.add(collection_run)
    db_session.commit()
    db_session.refresh(collection_run)

    response = client.post(
        "/api/v1/review-analyses",
        json={
            "source": {
                "type": "existing_collection",
                "collection_run_id": collection_run.id,
            }
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "COLLECTION_RUN_NOT_READY"


def test_get_review_analysis_metrics_and_sentiment_rating(
    client: TestClient,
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
        status="completed",
        sentiment_model="transformer_sentiment",
        dashboard_enabled=False,
        metrics_json={
            "total_reviews": 1,
            "average_rating": 5.0,
            "rating_distribution": {
                "1": {"count": 0, "percentage": 0.0},
                "2": {"count": 0, "percentage": 0.0},
                "3": {"count": 0, "percentage": 0.0},
                "4": {"count": 0, "percentage": 0.0},
                "5": {"count": 1, "percentage": 100.0},
            },
            "sentiment_distribution": {
                "positive": {"count": 1, "percentage": 100.0},
                "neutral": {"count": 0, "percentage": 0.0},
                "negative": {"count": 0, "percentage": 0.0},
            },
            "sentiment_confidence": {
                "average": 0.65,
                "min": 0.65,
                "max": 0.65,
            },
        },
        sentiment_rating_alignment_json={
            "sentiment_source": "sentiment_label",
            "alignment": {
                "aligned_count": 1,
                "conflict_count": 0,
                "alignment_rate": 100.0,
            },
            "matrix": {
                "1": {"positive": 0, "neutral": 0, "negative": 0},
                "2": {"positive": 0, "neutral": 0, "negative": 0},
                "3": {"positive": 0, "neutral": 0, "negative": 0},
                "4": {"positive": 0, "neutral": 0, "negative": 0},
                "5": {"positive": 1, "neutral": 0, "negative": 0},
            },
            "per_sentiment_alignment": {
                "positive": {
                    "aligned_count": 1,
                    "conflict_count": 0,
                    "total_count": 1,
                    "alignment_rate": 100.0,
                },
                "neutral": {
                    "aligned_count": 0,
                    "conflict_count": 0,
                    "total_count": 0,
                    "alignment_rate": 0.0,
                },
                "negative": {
                    "aligned_count": 0,
                    "conflict_count": 0,
                    "total_count": 0,
                    "alignment_rate": 0.0,
                },
            },
        },
        keywords_json={
            "positive": {
                "source_review_count": 1,
                "terms": [{"phrase": "great", "count": 1, "score": 1.0}],
            },
            "negative": {
                "source_review_count": 0,
                "terms": [],
            },
        },
        insights_json={
            "summary": "Analyzed 1 reviews with average rating 5.0.",
            "strengths": [
                {
                    "area": "Product value",
                    "evidence": "1 positive reviews contain recurring terms: great.",
                    "impact": "This strength supports the current average rating of 5.0.",
                    "keywords": ["great"],
                    "representative_reviews": ["Great app."],
                }
            ],
            "weaknesses": [],
            "metadata": {
                "review_count": 1,
                "generated_from": ["rating_metrics", "keywords"],
            },
        },
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)
    analysis_job = ReviewAnalysisJobModel(
        status="completed",
        source_type="existing_collection",
        collection_run_id=collection_run.id,
        analysis_run_id=analysis_run.id,
    )
    db_session.add(analysis_job)
    db_session.commit()
    db_session.refresh(analysis_job)

    metrics_response = client.get(f"/api/v1/review-analyses/{analysis_job.id}/metrics")
    sentiment_rating_response = client.get(
        f"/api/v1/review-analyses/{analysis_job.id}/sentiment-rating"
    )
    keywords_response = client.get(f"/api/v1/review-analyses/{analysis_job.id}/keywords")
    insights_response = client.get(f"/api/v1/review-analyses/{analysis_job.id}/insights")

    assert metrics_response.status_code == 200
    assert metrics_response.json()["total_reviews"] == 1
    assert sentiment_rating_response.status_code == 200
    assert sentiment_rating_response.json()["alignment"]["alignment_rate"] == 100.0
    assert "conflicting_reviews" not in sentiment_rating_response.json()
    assert sentiment_rating_response.json()["per_sentiment_alignment"]["positive"][
        "alignment_rate"
    ] == 100.0
    assert keywords_response.status_code == 200
    assert keywords_response.json()["positive"]["terms"][0]["phrase"] == "great"
    assert insights_response.status_code == 200
    assert insights_response.json()["strengths"][0]["area"] == "Product value"


def test_get_review_analysis_reviews_and_csv(
    client: TestClient,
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
    db_session.add(
        ReviewModel(
            collection_run_id=collection_run.id,
            external_review_id="external-1",
            app_id="570060128",
            country="us",
            title="Great",
            text="Great app.",
            rating=5,
            sentiment_label="positive",
        )
    )
    analysis_run = AnalysisRunModel(
        collection_run_id=collection_run.id,
        status="completed",
        sentiment_model="transformer_sentiment",
        dashboard_enabled=False,
    )
    db_session.add(analysis_run)
    db_session.commit()
    db_session.refresh(analysis_run)
    analysis_job = ReviewAnalysisJobModel(
        status="completed",
        source_type="existing_collection",
        collection_run_id=collection_run.id,
        analysis_run_id=analysis_run.id,
    )
    db_session.add(analysis_job)
    db_session.commit()
    db_session.refresh(analysis_job)

    reviews_response = client.get(f"/api/v1/review-analyses/{analysis_job.id}/reviews")
    csv_response = client.get(f"/api/v1/review-analyses/{analysis_job.id}/reviews.csv")

    assert reviews_response.status_code == 200
    assert reviews_response.json()[0]["text"] == "Great app."
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "review_analysis_" in csv_response.headers["content-disposition"]
    assert "Great app." in csv_response.text
