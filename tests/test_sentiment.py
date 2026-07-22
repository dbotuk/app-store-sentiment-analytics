from typing import Any

from app.nlp.sentiment import SentimentInput, analyze_sentiment, analyze_sentiments


def test_transformer_sentiment_keeps_model_label_when_rating_conflicts() -> None:
    result = analyze_sentiment(
        "The text is positive.",
        rating=1,
        classifier=lambda _: [
            {"label": "positive", "score": 0.93},
            {"label": "neutral", "score": 0.04},
            {"label": "negative", "score": 0.03},
        ],
    )

    assert result.model_label == "positive"
    assert result.final_label == "positive"
    assert result.rating_label == "negative"
    assert result.rating_conflict is True


def test_transformer_sentiment_supports_label_ids_from_three_class_models() -> None:
    result = analyze_sentiment(
        "The text is neutral.",
        rating=3,
        classifier=lambda _: [
            [
                {"label": "LABEL_0", "score": 0.10},
                {"label": "LABEL_1", "score": 0.81},
                {"label": "LABEL_2", "score": 0.09},
            ]
        ],
    )

    assert result.model_label == "neutral"
    assert result.model_score == 0.81
    assert result.rating_conflict is False


def test_transformer_sentiment_supports_star_labels() -> None:
    result = analyze_sentiment(
        "The text is highly positive.",
        rating=5,
        classifier=lambda _: [
            {"label": "5 stars", "score": 0.88},
            {"label": "1 star", "score": 0.04},
            {"label": "3 stars", "score": 0.08},
        ],
    )

    assert result.model_label == "positive"
    assert result.model_score == 0.88
    assert result.rating_conflict is False


def test_transformer_sentiment_batches_texts() -> None:
    calls: list[SentimentInput] = []

    def classifier(inputs: SentimentInput) -> Any:
        calls.append(inputs)
        assert isinstance(inputs, list)
        return [
            [{"label": "positive", "score": 0.90}],
            [{"label": "negative", "score": 0.91}],
        ]

    results = analyze_sentiments(
        ["Great app.", "Bad app."],
        ratings=[5, 1],
        classifier=classifier,
    )

    assert [result.model_label for result in results] == ["positive", "negative"]
    assert calls == [["Great app.", "Bad app."]]
