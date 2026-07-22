from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import ReviewCollectionRunModel, ReviewModel


def test_create_and_get_collection_run(client: TestClient) -> None:
    create_response = client.post(
        "/api/v1/collections",
        json={
            "app_id": "570060128",
            "country": "US",
            "limit": 50,
            "sort": "mostRecent",
            "sampling": "RANDOM",
            "random_seed": 7,
            "date_from": "2026-01-01",
            "date_to": "2026-01-31",
        },
    )

    assert create_response.status_code == 202
    created = create_response.json()
    collection_run_id = UUID(created["collection_run_id"])
    assert created["status"] == "queued"

    get_response = client.get(f"/api/v1/collections/{collection_run_id}")

    assert get_response.status_code == 200
    collection = get_response.json()
    assert collection["id"] == str(collection_run_id)
    assert collection["status"] == "queued"
    assert collection["app_id"] == "570060128"
    assert collection["country"] == "us"
    assert collection["requested_limit"] == 50
    assert collection["sampling"] == "RANDOM"
    assert collection["date_from"] == "2026-01-01"
    assert collection["date_to"] == "2026-01-31"
    assert collection["stored_count"] is None
    assert collection["warnings"] == []


def test_create_collection_rejects_invalid_date_range(client: TestClient) -> None:
    response = client.post(
        "/api/v1/collections",
        json={
            "app_id": "570060128",
            "country": "us",
            "date_from": "2026-02-01",
            "date_to": "2026-01-01",
        },
    )

    assert response.status_code == 422


def test_get_missing_collection_run_returns_error(client: TestClient) -> None:
    response = client.get("/api/v1/collections/00000000-0000-0000-0000-000000000001")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "COLLECTION_RUN_NOT_FOUND",
            "message": "Collection run 00000000-0000-0000-0000-000000000001 was not found.",
        }
    }


def test_download_collection_reviews_csv(client: TestClient, db_session: Session) -> None:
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
    db_session.commit()

    response = client.get(f"/api/v1/collections/{collection_run.id}/reviews.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "collection_" in response.headers["content-disposition"]
    assert "Great app." in response.text
    assert "sentiment_label" in response.text
