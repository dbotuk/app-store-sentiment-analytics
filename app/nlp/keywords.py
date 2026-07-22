from dataclasses import dataclass

from sklearn.feature_extraction.text import CountVectorizer

from app.db.models import ReviewModel

_CUSTOM_STOP_WORDS = {
    "app",
    "apps",
    "just",
    "really",
    "use",
    "using",
    "used",
}


@dataclass(frozen=True)
class KeywordItem:
    phrase: str
    count: int
    score: float


@dataclass(frozen=True)
class KeywordGroup:
    source_review_count: int
    terms: list[KeywordItem]


def extract_keywords_by_sentiment(
    reviews: list[ReviewModel],
    *,
    top_n: int = 15,
) -> dict[str, object]:
    positive_reviews = [
        review
        for review in reviews
        if review.sentiment_label == "positive"
    ]
    negative_reviews = [
        review
        for review in reviews
        if review.sentiment_label == "negative"
    ]
    return {
        "positive": _group_to_json(extract_keywords(positive_reviews, top_n=top_n)),
        "negative": _group_to_json(extract_keywords(negative_reviews, top_n=top_n)),
    }


def extract_keywords(reviews: list[ReviewModel], *, top_n: int = 15) -> KeywordGroup:
    texts = [
        review.clean_text or f"{review.title or ''} {review.text}".strip().lower()
        for review in reviews
        if (review.clean_text or review.text).strip()
    ]
    if not texts:
        return KeywordGroup(source_review_count=0, terms=[])

    try:
        vectorizer = CountVectorizer(
            ngram_range=(1, 3),
            stop_words="english",
            token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z']+\b",
        )
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        return KeywordGroup(source_review_count=len(texts), terms=[])

    feature_names = vectorizer.get_feature_names_out()
    counts = matrix.sum(axis=0).A1
    ranked_terms = sorted(
        (
            KeywordItem(
                phrase=phrase,
                count=int(count),
                score=round(float(count) / len(texts), 3),
            )
            for phrase, count in zip(feature_names, counts, strict=True)
            if int(count) > 0 and phrase not in _CUSTOM_STOP_WORDS
        ),
        key=lambda item: (-item.count, len(item.phrase.split()), item.phrase),
    )
    return KeywordGroup(source_review_count=len(texts), terms=ranked_terms[:top_n])


def _group_to_json(group: KeywordGroup) -> dict[str, object]:
    return {
        "source_review_count": group.source_review_count,
        "terms": [
            {
                "phrase": term.phrase,
                "count": term.count,
                "score": term.score,
            }
            for term in group.terms
        ],
    }
