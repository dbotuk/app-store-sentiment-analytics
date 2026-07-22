from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.review_analyses.schemas import (
    ExistingCollectionSource,
    NewCollectionSource,
    ReviewAnalysisCreateRequest,
)


def test_review_analysis_request_accepts_new_collection_source() -> None:
    request = ReviewAnalysisCreateRequest.model_validate(
        {
            "source": {
                "type": "new_collection",
                "collection": {
                    "app_id": "570060128",
                    "country": "us",
                    "limit": 100,
                },
            }
        }
    )

    assert isinstance(request.source, NewCollectionSource)
    assert request.source.collection.app_id == "570060128"
    assert request.analysis.generate_insights is True
    assert request.analysis.generate_dashboard is True


def test_review_analysis_request_accepts_existing_collection_source() -> None:
    collection_run_id = uuid4()

    request = ReviewAnalysisCreateRequest.model_validate(
        {
            "source": {
                "type": "existing_collection",
                "collection_run_id": str(collection_run_id),
            },
            "analysis": {
                "generate_insights": False,
                "generate_dashboard": False,
            },
        }
    )

    assert isinstance(request.source, ExistingCollectionSource)
    assert request.source.collection_run_id == collection_run_id
    assert request.analysis.generate_insights is False
    assert request.analysis.generate_dashboard is False
    assert request.analysis.insight_model is None


def test_review_analysis_request_rejects_insight_model_when_insights_disabled() -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysisCreateRequest.model_validate(
            {
                "source": {
                    "type": "existing_collection",
                    "collection_run_id": str(uuid4()),
                },
                "analysis": {
                    "generate_insights": False,
                    "insight_model": "gpt-test",
                },
            }
        )


def test_review_analysis_request_rejects_insight_provider_override() -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysisCreateRequest.model_validate(
            {
                "source": {
                    "type": "existing_collection",
                    "collection_run_id": str(uuid4()),
                },
                "analysis": {
                    "insight_provider": "openai",
                },
            }
        )


def test_review_analysis_request_rejects_sentiment_model_override() -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysisCreateRequest.model_validate(
            {
                "source": {
                    "type": "existing_collection",
                    "collection_run_id": str(uuid4()),
                },
                "analysis": {
                    "sentiment_model": "transformer_sentiment",
                },
            }
        )


def test_review_analysis_request_rejects_topic_modeling_config() -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysisCreateRequest.model_validate(
            {
                "source": {
                    "type": "existing_collection",
                    "collection_run_id": str(uuid4()),
                },
                "analysis": {
                    "enable_topic_modeling": True,
                },
            }
        )


def test_review_analysis_request_rejects_missing_existing_collection_id() -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysisCreateRequest.model_validate(
            {
                "source": {
                    "type": "existing_collection",
                }
            }
        )


def test_review_analysis_request_rejects_invalid_collection_limit() -> None:
    with pytest.raises(ValidationError):
        ReviewAnalysisCreateRequest.model_validate(
            {
                "source": {
                    "type": "new_collection",
                    "collection": {
                        "app_id": "570060128",
                        "limit": 101,
                    },
                }
            }
        )
