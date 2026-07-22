from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRunModel,
    ReviewAnalysisJobModel,
    ReviewCollectionRunModel,
    ReviewModel,
)
from app.reports.dashboard import (
    build_dashboard_payload,
    render_dashboard_html,
    save_dashboard_artifact,
)


def _completed_collection_with_review(db_session: Session) -> ReviewCollectionRunModel:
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
            text="Great app.",
            rating=5,
            sentiment_label="positive",
            clean_text="great app",
        )
    )
    db_session.commit()
    return collection_run


def _completed_analysis_run(collection_run_id: str) -> AnalysisRunModel:
    return AnalysisRunModel(
        collection_run_id=collection_run_id,
        status="completed",
        sentiment_model="transformer_sentiment",
        dashboard_enabled=True,
        metrics_json={
            "total_reviews": 1,
            "average_rating": 5.0,
            "rating_distribution": {
                "5": {"count": 1, "percentage": 100.0},
            },
            "sentiment_distribution": {
                "positive": {"count": 1, "percentage": 100.0},
            },
        },
        sentiment_rating_alignment_json={
            "alignment": {"alignment_rate": 100.0},
            "matrix": {},
        },
        keywords_json={
            "positive": {
                "source_review_count": 1,
                "terms": [{"phrase": "great", "count": 1, "score": 1.0}],
            },
            "negative": {"source_review_count": 0, "terms": []},
        },
        insights_json={
            "summary": "Analyzed 1 reviews with average rating 5.0.",
            "strengths": [],
            "weaknesses": [],
            "metadata": {
                "review_count": 1,
                "generated_from": [],
            },
        },
    )


def test_render_dashboard_html_contains_dashboard_sections(db_session: Session) -> None:
    collection_run = _completed_collection_with_review(db_session)
    analysis_run = _completed_analysis_run(collection_run.id)
    reviews = db_session.query(ReviewModel).all()

    html = render_dashboard_html(
        analysis_run=analysis_run,
        collection_run=collection_run,
        reviews=reviews,
    )

    assert "App Store Review Dashboard" in html
    assert "Rating Distribution" in html
    assert "Sentiment Distribution" in html
    assert "Keyword Word Cloud" in html
    assert "Current scope" in html
    assert 'class="insight-columns"' in html
    assert ".insight-columns {" in html
    assert ".pie-layout, .keyword-layout, .insight-columns" in html
    assert 'id="clear-filters"' in html
    assert 'id="sentiment-pie"' in html
    assert 'id="word-cloud"' in html
    assert "data-rating" in html
    assert "data-sentiment" in html
    assert "renderDashboard" in html
    assert "calculateScopeKeywords" in html
    assert "function buildInsights" not in html
    assert "Filtered product strengths" not in html
    assert "renderInsights(data.insights || {})" in html
    assert "Review Explorer" in html
    assert ".cloud-default { fill: var(--accent); }" in html
    assert ".cloud-neutral { fill: var(--neutral); }" in html
    assert 'return "cloud-default";' in html
    assert "Great app." in html
    assert "great" in html
    assert "Positive keywords" not in html
    assert "Negative keywords" not in html
    assert "data-keywords" not in html
    assert "keywordGroup" not in html


def test_dashboard_payload_uses_same_keyword_shape_for_general_view(
    db_session: Session,
) -> None:
    collection_run = _completed_collection_with_review(db_session)
    analysis_run = _completed_analysis_run(collection_run.id)
    reviews = db_session.query(ReviewModel).all()

    payload = build_dashboard_payload(
        analysis_run=analysis_run,
        collection_run=collection_run,
        reviews=reviews,
    )

    assert payload["keywords"]["positive"] == {
        "source_review_count": 1,
        "terms": [{"phrase": "great", "count": 1, "score": 1.0}],
    }
    assert payload["keywords"]["negative"] == {
        "source_review_count": 0,
        "terms": [],
    }


def test_save_dashboard_artifact_writes_html(db_session: Session, tmp_path: Path) -> None:
    collection_run = _completed_collection_with_review(db_session)
    analysis_run = _completed_analysis_run(collection_run.id)
    reviews = db_session.query(ReviewModel).all()

    path = save_dashboard_artifact(
        analysis_run=analysis_run,
        collection_run=collection_run,
        reviews=reviews,
        output_dir=tmp_path,
    )

    assert Path(path).exists()
    assert "App Store Review Dashboard" in Path(path).read_text(encoding="utf-8")


def test_get_review_analysis_dashboard_endpoint(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    collection_run = _completed_collection_with_review(db_session)
    analysis_run = _completed_analysis_run(collection_run.id)
    dashboard_path = save_dashboard_artifact(
        analysis_run=analysis_run,
        collection_run=collection_run,
        reviews=db_session.query(ReviewModel).all(),
        output_dir=tmp_path,
    )
    analysis_run.dashboard_path = dashboard_path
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

    response = client.get(f"/api/v1/review-analyses/{UUID(analysis_job.id)}/dashboard.html")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "App Store Review Dashboard" in response.text
