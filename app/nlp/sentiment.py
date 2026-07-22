import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import import_module
from threading import Lock
from typing import Any, Literal, TypeAlias, cast

SentimentLabel = Literal["positive", "neutral", "negative"]
SentimentInput: TypeAlias = str | list[str]
SentimentPipeline: TypeAlias = Callable[[SentimentInput], Any]

_LABEL_ALIASES: dict[str, SentimentLabel] = {
    "negative": "negative",
    "neg": "negative",
    "label 0": "negative",
    "0": "negative",
    "1 star": "negative",
    "1 stars": "negative",
    "2 stars": "negative",
    "neutral": "neutral",
    "neu": "neutral",
    "label 1": "neutral",
    "1": "neutral",
    "3 stars": "neutral",
    "positive": "positive",
    "pos": "positive",
    "label 2": "positive",
    "2": "positive",
    "4 stars": "positive",
    "5 stars": "positive",
}
_TRANSFORMER_PIPELINE_LOCK = Lock()
_TRANSFORMER_PIPELINE: SentimentPipeline | None = None


@dataclass(frozen=True)
class SentimentResult:
    model_label: SentimentLabel
    model_score: float
    final_label: SentimentLabel
    final_score: float
    rating_label: SentimentLabel
    rating_conflict: bool


def analyze_sentiment(
    text: str,
    *,
    rating: int,
    classifier: SentimentPipeline | None = None,
) -> SentimentResult:
    model_label, model_score = _transformer_sentiment(text, classifier=classifier)
    return _build_sentiment_result(
        model_label=model_label,
        model_score=model_score,
        rating=rating,
    )


def analyze_sentiments(
    texts: Sequence[str],
    *,
    ratings: Sequence[int],
    classifier: SentimentPipeline | None = None,
) -> list[SentimentResult]:
    if len(texts) != len(ratings):
        raise ValueError("texts and ratings must have the same length.")
    model_results = _transformer_sentiments(texts, classifier=classifier)
    return [
        _build_sentiment_result(
            model_label=model_label,
            model_score=model_score,
            rating=rating,
        )
        for (model_label, model_score), rating in zip(model_results, ratings, strict=True)
    ]


def _build_sentiment_result(
    *,
    model_label: SentimentLabel,
    model_score: float,
    rating: int,
) -> SentimentResult:
    rating_label = sentiment_from_rating(rating)
    rating_conflict = not is_sentiment_aligned_with_rating(
        rating=rating,
        sentiment_label=model_label,
    )

    return SentimentResult(
        model_label=model_label,
        model_score=model_score,
        final_label=model_label,
        final_score=model_score,
        rating_label=rating_label,
        rating_conflict=rating_conflict,
    )


def sentiment_from_rating(rating: int) -> SentimentLabel:
    if rating <= 2:
        return "negative"
    if rating >= 4:
        return "positive"
    return "neutral"


def is_sentiment_aligned_with_rating(*, rating: int, sentiment_label: str) -> bool:
    return sentiment_label == sentiment_from_rating(rating)


def _transformer_sentiment(
    text: str,
    *,
    classifier: SentimentPipeline | None = None,
) -> tuple[SentimentLabel, float]:
    return _transformer_sentiments([text], classifier=classifier)[0]


def _transformer_sentiments(
    texts: Sequence[str],
    *,
    classifier: SentimentPipeline | None = None,
) -> list[tuple[SentimentLabel, float]]:
    if not texts:
        return []
    sentiment_classifier = classifier or _get_transformer_pipeline()
    prediction_groups = _prediction_groups(sentiment_classifier(list(texts)))
    if len(prediction_groups) != len(texts):
        raise RuntimeError(
            "Transformer sentiment model returned an unexpected number of predictions."
        )

    results: list[tuple[SentimentLabel, float]] = []
    for predictions in prediction_groups:
        if not predictions:
            raise RuntimeError("Transformer sentiment model returned no predictions.")
        best_prediction = max(predictions, key=_prediction_score)
        raw_label = str(best_prediction.get("label", ""))
        results.append(
            (
                _normalize_model_label(raw_label),
                round(_prediction_score(best_prediction), 3),
            )
        )
    return results


def _get_transformer_pipeline() -> SentimentPipeline:
    global _TRANSFORMER_PIPELINE

    with _TRANSFORMER_PIPELINE_LOCK:
        if _TRANSFORMER_PIPELINE is None:
            _TRANSFORMER_PIPELINE = _load_transformer_pipeline()
        return _TRANSFORMER_PIPELINE


def preload_sentiment_model() -> None:
    _get_transformer_pipeline()


def clear_transformer_pipeline_cache() -> None:
    global _TRANSFORMER_PIPELINE

    with _TRANSFORMER_PIPELINE_LOCK:
        _TRANSFORMER_PIPELINE = None


def _load_transformer_pipeline() -> SentimentPipeline:
    from app.core.config import settings

    try:
        transformers = cast(Any, import_module("transformers"))
    except ImportError as exc:
        raise RuntimeError(
            "Transformer sentiment analysis requires the 'transformers' and 'torch' "
            "packages. Install project dependencies with `pip install -e .`."
        ) from exc

    # Prevent Transformers from starting a non-daemon safetensors conversion thread
    # for .bin-only models, which can keep CLI report generation processes alive.
    os.environ.setdefault("DISABLE_SAFETENSORS_CONVERSION", "1")

    return cast(
        SentimentPipeline,
        transformers.pipeline(
            "sentiment-analysis",
            model=settings.sentiment_transformer_model,
            device=settings.sentiment_transformer_device,
            top_k=None,
            truncation=True,
            max_length=settings.sentiment_transformer_max_length,
        ),
    )


def _prediction_groups(raw_predictions: Any) -> list[list[dict[str, Any]]]:
    if isinstance(raw_predictions, dict):
        return [[raw_predictions]]
    if not isinstance(raw_predictions, list):
        return []
    if all(isinstance(item, dict) for item in raw_predictions):
        return [[item for item in raw_predictions if isinstance(item, dict)]]

    groups: list[list[dict[str, Any]]] = []
    for prediction_group in raw_predictions:
        if isinstance(prediction_group, dict):
            groups.append([prediction_group])
            continue
        if isinstance(prediction_group, list):
            groups.append(
                [
                    item
                    for item in prediction_group
                    if isinstance(item, dict)
                ]
            )
    return groups


def _prediction_score(prediction: dict[str, Any]) -> float:
    try:
        return float(prediction.get("score", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _normalize_model_label(label: str) -> SentimentLabel:
    normalized = " ".join(label.strip().lower().replace("_", " ").split())
    alias = _LABEL_ALIASES.get(normalized)
    if alias is not None:
        return alias
    raise ValueError(f"Unsupported transformer sentiment label: {label!r}.")
