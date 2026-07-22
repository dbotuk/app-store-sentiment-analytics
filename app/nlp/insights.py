from __future__ import annotations

import email.utils
import json
import time
from typing import Any

import httpx

from app.core.config import settings
from app.db.models import ReviewModel
from app.nlp.evidence import (
    SentimentGroup,
    SentimentKeywordEvidence,
    build_aligned_keyword_evidence,
)

INSIGHTS_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "strengths", "weaknesses"],
    "properties": {
        "summary": {
            "type": "string",
            "description": (
                "One standalone paragraph with the overall product-level summary of "
                "the review analysis."
            ),
        },
        "strengths": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "area",
                    "evidence",
                    "impact",
                    "keywords",
                    "representative_reviews",
                ],
                "properties": {
                    "area": {"type": "string"},
                    "evidence": {"type": "string"},
                    "impact": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "representative_reviews": {
                        "type": "array",
                        "maxItems": 2,
                        "items": {"type": "string"},
                    },
                },
            },
        },
        "weaknesses": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "area",
                    "priority",
                    "evidence",
                    "recommendation",
                    "keywords",
                    "representative_reviews",
                ],
                "properties": {
                    "area": {"type": "string"},
                    "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                    "evidence": {"type": "string"},
                    "recommendation": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "representative_reviews": {
                        "type": "array",
                        "maxItems": 2,
                        "items": {"type": "string"},
                    },
                },
            },
        },
    },
}

RETRYABLE_OPENAI_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def generate_insights(
    *,
    reviews: list[ReviewModel],
    metrics: dict[str, Any],
    sentiment_rating: dict[str, Any],
    keywords: dict[str, Any],
    model: str | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required for insight generation.")

    selected_model = model or settings.insights_model
    request_payload = _request_payload(
        model=selected_model,
        evidence=_evidence_payload(
            reviews=reviews,
            metrics=metrics,
            sentiment_rating=sentiment_rating,
            keywords=keywords,
        ),
    )

    owns_client = client is None
    http_client = client or httpx.Client(timeout=settings.openai_timeout_seconds)
    try:
        response = _post_with_retries(
            client=http_client,
            url=f"{settings.openai_base_url.rstrip('/')}/responses",
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            payload=request_payload,
        )
        response.raise_for_status()
        insights = _parse_response(response.json())
        return _with_metadata(
            _normalize_insights(
                insights,
                review_count=_review_count(metrics=metrics, reviews=reviews),
            ),
            provider="openai",
            model=selected_model,
        )
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"OpenAI insight generation failed: {_openai_http_error_message(exc.response)}"
        ) from exc
    except (httpx.HTTPError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"OpenAI insight generation failed: {exc}") from exc
    finally:
        if owns_client:
            http_client.close()


def disabled_insights(*, review_count: int) -> dict[str, Any]:
    return {
        "summary": "Insights generation was disabled for this analysis run.",
        "strengths": [],
        "weaknesses": [],
        "metadata": {
            "review_count": review_count,
            "generated_from": ["insights_disabled"],
            "insight_provider": "disabled",
            "insight_model": None,
        },
    }


def _post_with_retries(
    *,
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
) -> httpx.Response:
    max_attempts = max(int(settings.openai_max_retries), 0) + 1
    last_transport_error: httpx.TransportError | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            response = client.post(url, headers=headers, json=payload)
        except httpx.TransportError as exc:
            last_transport_error = exc
            if attempt >= max_attempts:
                raise
            _sleep_before_retry(attempt=attempt, response=None)
            continue

        if response.status_code not in RETRYABLE_OPENAI_STATUS_CODES or attempt >= max_attempts:
            return response
        _sleep_before_retry(attempt=attempt, response=response)

    if last_transport_error is not None:
        raise last_transport_error
    raise RuntimeError("OpenAI request retry loop ended without a response.")


def _sleep_before_retry(*, attempt: int, response: httpx.Response | None) -> None:
    time.sleep(_retry_delay_seconds(attempt=attempt, response=response))


def _retry_delay_seconds(*, attempt: int, response: httpx.Response | None) -> float:
    if response is not None:
        retry_after = response.headers.get("retry-after")
        if retry_after:
            parsed_delay = _parse_retry_after_seconds(retry_after)
            if parsed_delay is not None:
                return parsed_delay
    base_delay_seconds: float = settings.openai_retry_backoff_seconds
    multiplier: float = 2.0 ** float(attempt - 1)
    delay_seconds: float = base_delay_seconds * multiplier
    return delay_seconds


def _parse_retry_after_seconds(value: str) -> float | None:
    try:
        return max(float(value), 0.0)
    except ValueError:
        try:
            parsed_date = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if parsed_date is None:
            return None
        return max(parsed_date.timestamp() - time.time(), 0.0)


def _openai_http_error_message(response: httpx.Response) -> str:
    detail = _response_error_detail(response)
    message = f"OpenAI API returned {response.status_code} {response.reason_phrase}"
    if detail:
        return f"{message}: {detail}"
    return message


def _response_error_detail(response: httpx.Response) -> str | None:
    try:
        body = response.json()
    except json.JSONDecodeError:
        text = response.text.strip()
        return text[:500] if text else None

    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message:
                return message[:500]
        if isinstance(error, str) and error:
            return error[:500]
    return json.dumps(body, ensure_ascii=False)[:500]


def _request_payload(*, model: str, evidence: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": model,
        "instructions": (
            "You are a senior product analyst. Generate concise, actionable App Store "
            "review insights. Use only the provided evidence. Do not invent counts, "
            "percentages, review quotes, features, or issues. Prioritize aligned "
            "positive/negative keyword evidence and sampled representative reviews. "
            "Write summary as one standalone paragraph with the overall product-level "
            "conclusion before strengths and weaknesses. Return at most 3 strengths "
            "and 3 weaknesses. Keep recommendations specific and compact."
        ),
        "input": json.dumps(evidence, ensure_ascii=False),
        "max_output_tokens": settings.insights_max_output_tokens,
        "text": {
            "format": {
                "type": "json_schema",
                "name": "app_store_review_insights",
                "strict": True,
                "schema": INSIGHTS_JSON_SCHEMA,
            }
        },
    }


def _evidence_payload(
    *,
    reviews: list[ReviewModel],
    metrics: dict[str, Any],
    sentiment_rating: dict[str, Any],
    keywords: dict[str, Any],
) -> dict[str, Any]:
    aligned_keyword_evidence = build_aligned_keyword_evidence(reviews)
    return {
        "metrics": metrics,
        "sentiment_rating_alignment": {
            "alignment": sentiment_rating.get("alignment", {}),
            "matrix": sentiment_rating.get("matrix", {}),
            "per_sentiment_alignment": sentiment_rating.get("per_sentiment_alignment", {}),
        },
        "keywords": {
            "positive": _top_keyword_group(keywords, "positive"),
            "negative": _top_keyword_group(keywords, "negative"),
        },
        "aligned_exclusive_keywords": _aligned_keyword_payload(aligned_keyword_evidence),
        "representative_reviews": _representative_review_payload(
            aligned_keyword_evidence=aligned_keyword_evidence,
        ),
    }


def _top_keyword_group(keywords: dict[str, Any], group: str, limit: int = 12) -> dict[str, Any]:
    group_value = keywords.get(group, {})
    if not isinstance(group_value, dict):
        return {"source_review_count": 0, "terms": []}
    terms = group_value.get("terms", [])
    return {
        "source_review_count": group_value.get("source_review_count", 0),
        "terms": terms[:limit] if isinstance(terms, list) else [],
    }


def _representative_review_payload(
    *,
    aligned_keyword_evidence: dict[SentimentGroup, SentimentKeywordEvidence],
) -> dict[str, Any]:
    return {
        "positive": _keyword_review_groups(aligned_keyword_evidence["positive"]),
        "negative": _keyword_review_groups(aligned_keyword_evidence["negative"]),
    }


def _aligned_keyword_payload(
    evidence: dict[SentimentGroup, SentimentKeywordEvidence],
) -> dict[str, Any]:
    return {
        sentiment: {
            "source_review_count": group.source_review_count,
            "terms": [
                {
                    "phrase": term.phrase,
                    "count": term.count,
                    "score": term.score,
                    "sampled_review_count": len(term.representative_reviews),
                }
                for term in group.terms
            ],
        }
        for sentiment, group in evidence.items()
    }


def _keyword_review_groups(group: SentimentKeywordEvidence) -> list[dict[str, Any]]:
    return [
        {
            "keyword": term.phrase,
            "keyword_count": term.count,
            "keyword_score": term.score,
            "source_review_count": term.source_review_count,
            "reviews": [_review_payload(review) for review in term.representative_reviews],
        }
        for term in group.terms
    ]


def _review_payload(review: ReviewModel) -> dict[str, Any]:
    return {
        "title": review.title,
        "rating": review.rating,
        "sentiment": review.sentiment_label,
        "text": review.text[:500],
    }


def _parse_response(payload: dict[str, Any]) -> dict[str, Any]:
    _raise_for_incomplete_response(payload)
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        value = _loads_response_json(output_text)
        if isinstance(value, dict):
            return value

    for item in payload.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if not isinstance(content, dict):
                continue
            text = content.get("text")
            if isinstance(text, str) and text.strip():
                value = _loads_response_json(text)
                if isinstance(value, dict):
                    return value
    raise ValueError("OpenAI response did not contain JSON output text.")


def _raise_for_incomplete_response(payload: dict[str, Any]) -> None:
    if payload.get("status") != "incomplete":
        return
    reason = None
    incomplete_details = payload.get("incomplete_details")
    if isinstance(incomplete_details, dict):
        raw_reason = incomplete_details.get("reason")
        if isinstance(raw_reason, str):
            reason = raw_reason
    message = "OpenAI response was incomplete"
    if reason:
        message = f"{message}: {reason}"
    if reason == "max_output_tokens":
        message = (
            f"{message}. Increase INSIGHTS_MAX_OUTPUT_TOKENS or request a more compact "
            "insight response."
        )
    raise ValueError(message)


def _loads_response_json(text: str) -> dict[str, Any] | list[Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "OpenAI returned invalid or truncated JSON output. Increase "
            "INSIGHTS_MAX_OUTPUT_TOKENS or request a more compact insight response."
        ) from exc
    if not isinstance(value, dict | list):
        raise ValueError("OpenAI response JSON output must be an object or array.")
    return value


def _normalize_insights(
    insights: dict[str, Any],
    *,
    review_count: int,
) -> dict[str, Any]:
    return {
        "summary": str(insights.get("summary") or ""),
        "strengths": _normalize_strengths(insights.get("strengths", [])),
        "weaknesses": _normalize_weaknesses(insights.get("weaknesses", [])),
        "metadata": {
            "review_count": review_count,
            "generated_from": [
                "rating_metrics",
                "sentiment_metrics",
                "sentiment_rating_alignment",
                "keywords",
                "aligned_exclusive_keywords",
                "representative_reviews",
            ],
        },
    }


def _review_count(*, metrics: dict[str, Any], reviews: list[ReviewModel]) -> int:
    try:
        return int(metrics.get("total_reviews", len(reviews)))
    except (TypeError, ValueError):
        return len(reviews)


def _normalize_strengths(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    strengths: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        strengths.append(
            {
                "area": str(item.get("area", "")),
                "evidence": str(item.get("evidence", "")),
                "impact": str(item.get("impact", "")),
                "keywords": _string_list(item.get("keywords", [])),
                "representative_reviews": _string_list(
                    item.get("representative_reviews", [])
                ),
            }
        )
    return strengths


def _normalize_weaknesses(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    weaknesses: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        priority = str(item.get("priority", "medium"))
        weaknesses.append(
            {
                "area": str(item.get("area", "")),
                "priority": priority if priority in {"high", "medium", "low"} else "medium",
                "evidence": str(item.get("evidence", "")),
                "recommendation": str(item.get("recommendation", "")),
                "keywords": _string_list(item.get("keywords", [])),
                "representative_reviews": _string_list(
                    item.get("representative_reviews", [])
                ),
            }
        )
    return weaknesses


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item is not None]


def _with_metadata(
    insights: dict[str, Any],
    *,
    provider: str,
    model: str,
) -> dict[str, Any]:
    result = dict(insights)
    metadata = dict(result.get("metadata", {}))
    generated_from = metadata.get("generated_from", [])
    if not isinstance(generated_from, list):
        generated_from = []
    generated_from = [str(item) for item in generated_from]
    if provider == "openai" and "openai_gpt_insights" not in generated_from:
        generated_from.append("openai_gpt_insights")
    metadata["generated_from"] = generated_from
    metadata["insight_provider"] = provider
    metadata["insight_model"] = model
    result["metadata"] = metadata
    return result
