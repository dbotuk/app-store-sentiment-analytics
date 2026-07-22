import random
import re
from dataclasses import dataclass
from typing import Literal

from app.db.models import ReviewModel
from app.nlp.keywords import KeywordItem, extract_keywords

SentimentGroup = Literal["positive", "negative"]

_SENTIMENT_GROUPS: tuple[SentimentGroup, SentimentGroup] = ("positive", "negative")
_DEFAULT_KEYWORD_LIMIT = 3
_DEFAULT_REVIEWS_PER_KEYWORD = 5
_KEYWORD_CANDIDATE_LIMIT = 50
_TEXT_BOUNDARY = r"[a-z0-9']"


@dataclass(frozen=True)
class KeywordEvidence:
    phrase: str
    count: int
    score: float
    source_review_count: int
    representative_reviews: list[ReviewModel]


@dataclass(frozen=True)
class SentimentKeywordEvidence:
    source_review_count: int
    terms: list[KeywordEvidence]


def build_aligned_keyword_evidence(
    reviews: list[ReviewModel],
    *,
    keyword_limit: int = _DEFAULT_KEYWORD_LIMIT,
    reviews_per_keyword: int = _DEFAULT_REVIEWS_PER_KEYWORD,
    random_seed: int = 42,
) -> dict[SentimentGroup, SentimentKeywordEvidence]:
    aligned_reviews = {
        sentiment: [
            review
            for review in reviews
            if _is_aligned_review(review, sentiment=sentiment)
        ]
        for sentiment in _SENTIMENT_GROUPS
    }
    candidate_terms = {
        sentiment: extract_keywords(
            aligned_reviews[sentiment],
            top_n=_KEYWORD_CANDIDATE_LIMIT,
        ).terms
        for sentiment in _SENTIMENT_GROUPS
    }

    rng = random.Random(random_seed)
    used_review_keys: set[str] = set()
    return {
        sentiment: SentimentKeywordEvidence(
            source_review_count=len(aligned_reviews[sentiment]),
            terms=_build_keyword_evidence(
                terms=_exclusive_terms(
                    candidate_terms[sentiment],
                    opposite_reviews=aligned_reviews[_opposite_sentiment(sentiment)],
                    limit=keyword_limit,
                ),
                reviews=aligned_reviews[sentiment],
                sentiment=sentiment,
                reviews_per_keyword=reviews_per_keyword,
                used_review_keys=used_review_keys,
                rng=rng,
            ),
        )
        for sentiment in _SENTIMENT_GROUPS
    }


def _build_keyword_evidence(
    *,
    terms: list[KeywordItem],
    reviews: list[ReviewModel],
    sentiment: SentimentGroup,
    reviews_per_keyword: int,
    used_review_keys: set[str],
    rng: random.Random,
) -> list[KeywordEvidence]:
    evidence_terms: list[KeywordEvidence] = []
    for term in terms:
        sampled_reviews = _sample_reviews_for_keyword(
            reviews=reviews,
            phrase=term.phrase,
            used_review_keys=used_review_keys,
            limit=reviews_per_keyword,
            rng=rng,
        )
        if not sampled_reviews:
            continue
        evidence_terms.append(
            KeywordEvidence(
                phrase=term.phrase,
                count=term.count,
                score=term.score,
                source_review_count=len(reviews),
                representative_reviews=sampled_reviews,
            )
        )
    return evidence_terms


def _exclusive_terms(
    terms: list[KeywordItem],
    *,
    opposite_reviews: list[ReviewModel],
    limit: int,
) -> list[KeywordItem]:
    exclusive_terms: list[KeywordItem] = []
    for term in terms:
        if any(_review_contains_phrase(review, term.phrase) for review in opposite_reviews):
            continue
        exclusive_terms.append(term)
        if len(exclusive_terms) >= limit:
            break
    return exclusive_terms


def _sample_reviews_for_keyword(
    *,
    reviews: list[ReviewModel],
    phrase: str,
    used_review_keys: set[str],
    limit: int,
    rng: random.Random,
) -> list[ReviewModel]:
    candidates = [
        review
        for review in reviews
        if _review_key(review) not in used_review_keys
        and _review_contains_phrase(review, phrase)
    ]
    rng.shuffle(candidates)
    selected = candidates[:limit]
    used_review_keys.update(_review_key(review) for review in selected)
    return selected


def _is_aligned_review(review: ReviewModel, *, sentiment: SentimentGroup) -> bool:
    if review.sentiment_label != sentiment:
        return False
    if review.sentiment_rating_conflict is True:
        return False
    return _sentiment_from_rating(review.rating) == sentiment


def _sentiment_from_rating(rating: int) -> str:
    if rating <= 2:
        return "negative"
    if rating >= 4:
        return "positive"
    return "neutral"


def _opposite_sentiment(sentiment: SentimentGroup) -> SentimentGroup:
    return "negative" if sentiment == "positive" else "positive"


def _review_contains_phrase(review: ReviewModel, phrase: str) -> bool:
    normalized_text = _review_search_text(review)
    normalized_phrase = phrase.strip().lower()
    if not normalized_phrase:
        return False
    pattern = (
        rf"(?<!{_TEXT_BOUNDARY}){re.escape(normalized_phrase)}"
        rf"(?!{_TEXT_BOUNDARY})"
    )
    return re.search(pattern, normalized_text) is not None


def _review_search_text(review: ReviewModel) -> str:
    return f"{review.title or ''} {review.text}".lower()


def _review_key(review: ReviewModel) -> str:
    if review.external_review_id:
        return str(review.external_review_id)
    if review.id:
        return str(review.id)
    return "\0".join(
        [
            str(review.title or ""),
            review.text,
            str(review.rating),
            str(review.review_created_at or ""),
        ]
    )
