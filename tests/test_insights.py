import json
from typing import Any

import httpx
import pytest

from app.core.config import settings
from app.db.models import ReviewModel
from app.nlp.insights import generate_insights


def _review() -> ReviewModel:
    return ReviewModel(
        collection_run_id="collection",
        app_id="570060128",
        country="us",
        title="Billing issue",
        text="The subscription cancellation flow is confusing. Subscription settings are unclear.",
        rating=2,
        sentiment_label="negative",
        sentiment_rating_conflict=False,
    )


def test_generate_insights_uses_responses_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.test/v1")
    seen_request: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_request["url"] = str(request.url)
        seen_request["authorization"] = request.headers["authorization"]
        seen_request["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "output_text": json.dumps(
                    {
                        "summary": "Users value the product, but cancellation is a risk.",
                        "strengths": [
                            {
                                "area": "Useful subscription management",
                                "evidence": "The evidence includes a subscription review.",
                                "impact": "Users still see product utility.",
                                "keywords": ["subscription"],
                                "representative_reviews": [
                                    "The subscription cancellation flow is confusing."
                                ],
                            }
                        ],
                        "weaknesses": [
                            {
                                "area": "Billing clarity",
                                "priority": "high",
                                "evidence": "The negative review mentions subscription.",
                                "recommendation": "Clarify cancellation and renewal messaging.",
                                "keywords": ["subscription"],
                                "representative_reviews": [
                                    "The app is useful, but the subscription "
                                    "cancellation flow is confusing."
                                ],
                            }
                        ],
                    }
                )
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    insights = generate_insights(
        reviews=[_review()],
        metrics={"total_reviews": 1, "average_rating": 2.0},
        sentiment_rating={
            "alignment": {"alignment_rate": 100.0},
            "matrix": {},
            "per_sentiment_alignment": {
                "positive": {
                    "aligned_count": 0,
                    "conflict_count": 0,
                    "total_count": 0,
                    "alignment_rate": 0.0,
                },
                "neutral": {
                    "aligned_count": 0,
                    "conflict_count": 0,
                    "total_count": 0,
                    "alignment_rate": 0.0,
                },
                "negative": {
                    "aligned_count": 1,
                    "conflict_count": 0,
                    "total_count": 1,
                    "alignment_rate": 100.0,
                },
            },
        },
        keywords={
            "positive": {"source_review_count": 0, "terms": []},
            "negative": {
                "source_review_count": 1,
                "terms": [{"phrase": "subscription", "count": 1, "score": 1.0}],
            },
        },
        model="gpt-test",
        client=client,
    )

    assert seen_request["url"] == "https://api.openai.test/v1/responses"
    assert seen_request["authorization"] == "Bearer test-key"
    assert seen_request["payload"]["model"] == "gpt-test"
    assert seen_request["payload"]["max_output_tokens"] == settings.insights_max_output_tokens
    assert "summary as one standalone paragraph" in seen_request["payload"]["instructions"]
    assert seen_request["payload"]["text"]["format"]["type"] == "json_schema"
    output_schema = seen_request["payload"]["text"]["format"]["schema"]
    assert (
        output_schema["properties"]["summary"]["description"]
        == "One standalone paragraph with the overall product-level summary of "
        "the review analysis."
    )
    assert output_schema["properties"]["strengths"]["maxItems"] == 3
    assert output_schema["properties"]["weaknesses"]["maxItems"] == 3
    evidence_payload = json.loads(seen_request["payload"]["input"])
    assert "baseline_insights" not in evidence_payload
    assert (
        evidence_payload["sentiment_rating_alignment"]["per_sentiment_alignment"][
            "negative"
        ]["alignment_rate"]
        == 100.0
    )
    assert "conflicting_reviews" not in evidence_payload["sentiment_rating_alignment"]
    assert "rating_sentiment_conflicts" not in evidence_payload["representative_reviews"]
    assert evidence_payload["aligned_exclusive_keywords"]["negative"]["terms"][0][
        "phrase"
    ] == "subscription"
    assert evidence_payload["representative_reviews"]["negative"][0][
        "keyword"
    ] == "subscription"
    assert evidence_payload["representative_reviews"]["negative"][0]["reviews"][0][
        "rating"
    ] == 2
    assert insights["summary"] == "Users value the product, but cancellation is a risk."
    assert insights["strengths"][0]["area"] == "Useful subscription management"
    assert insights["weaknesses"][0]["area"] == "Billing clarity"
    assert insights["metadata"]["insight_provider"] == "openai"
    assert insights["metadata"]["insight_model"] == "gpt-test"
    assert "openai_gpt_insights" in insights["metadata"]["generated_from"]


def test_generate_insights_retries_openai_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.test/v1")
    monkeypatch.setattr(settings, "openai_max_retries", 1)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                429,
                headers={"retry-after": "0"},
                json={"error": {"message": "Rate limit reached."}},
            )
        return httpx.Response(
            200,
            json={
                "output_text": json.dumps(
                    {
                        "summary": "Users report billing friction.",
                        "strengths": [],
                        "weaknesses": [
                            {
                                "area": "Billing clarity",
                                "priority": "high",
                                "evidence": "Subscription appears in negative evidence.",
                                "recommendation": "Clarify subscription cancellation.",
                                "keywords": ["subscription"],
                                "representative_reviews": [
                                    "The subscription cancellation flow is confusing."
                                ],
                            }
                        ],
                    }
                )
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    insights = generate_insights(
        reviews=[_review()],
        metrics={"total_reviews": 1, "average_rating": 2.0},
        sentiment_rating={"alignment": {"alignment_rate": 100.0}, "matrix": {}},
        keywords={
            "positive": {"source_review_count": 0, "terms": []},
            "negative": {
                "source_review_count": 1,
                "terms": [{"phrase": "subscription", "count": 1, "score": 1.0}],
            },
        },
        model="gpt-test",
        client=client,
    )

    assert calls == 2
    assert insights["summary"] == "Users report billing friction."


def test_generate_insights_requires_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", None)

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY is required"):
        generate_insights(
            reviews=[_review()],
            metrics={"total_reviews": 1, "average_rating": 2.0},
            sentiment_rating={"alignment": {"alignment_rate": 100.0}, "matrix": {}},
            keywords={"positive": {}, "negative": {}},
            model="gpt-test",
        )


def test_generate_insights_reports_truncated_openai_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.test/v1")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"output_text": '{"summary": "unfinished'})

    client = httpx.Client(transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="invalid or truncated JSON"):
        generate_insights(
            reviews=[_review()],
            metrics={"total_reviews": 1, "average_rating": 2.0},
            sentiment_rating={"alignment": {"alignment_rate": 100.0}, "matrix": {}},
            keywords={"positive": {}, "negative": {}},
            model="gpt-test",
            client=client,
        )


def test_generate_insights_reports_incomplete_openai_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.test/v1")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="Increase INSIGHTS_MAX_OUTPUT_TOKENS"):
        generate_insights(
            reviews=[_review()],
            metrics={"total_reviews": 1, "average_rating": 2.0},
            sentiment_rating={"alignment": {"alignment_rate": 100.0}, "matrix": {}},
            keywords={"positive": {}, "negative": {}},
            model="gpt-test",
            client=client,
        )


def test_generate_insights_raises_on_api_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.test/v1")
    monkeypatch.setattr(settings, "openai_max_retries", 0)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "failed"}})

    client = httpx.Client(transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="OpenAI API returned 500"):
        generate_insights(
            reviews=[_review()],
            metrics={"total_reviews": 1, "average_rating": 2.0},
            sentiment_rating={"alignment": {"alignment_rate": 100.0}, "matrix": {}},
            keywords={"positive": {}, "negative": {}},
            model="gpt-test",
            client=client,
        )
