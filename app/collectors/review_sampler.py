from collections import defaultdict
from collections.abc import Sequence
from random import Random

from app.collectors.app_store_client import CollectedReview


def sample_reviews(
    reviews: Sequence[CollectedReview],
    *,
    strategy: str,
    limit: int,
    random_seed: int | None = None,
) -> list[CollectedReview]:
    if limit <= 0:
        return []
    if strategy == "LATEST":
        return list(reviews[:limit])
    if strategy == "RANDOM":
        return _random_sample(reviews, limit=limit, random_seed=random_seed)
    if strategy == "BALANCED":
        return _balanced_by_rating(reviews, limit=limit, random_seed=random_seed)
    raise ValueError(f"Unsupported sampling strategy: {strategy}")


def _random_sample(
    reviews: Sequence[CollectedReview],
    *,
    limit: int,
    random_seed: int | None,
) -> list[CollectedReview]:
    if len(reviews) <= limit:
        return list(reviews)
    rng = Random(random_seed)
    return rng.sample(list(reviews), limit)


def _balanced_by_rating(
    reviews: Sequence[CollectedReview],
    *,
    limit: int,
    random_seed: int | None,
) -> list[CollectedReview]:
    if len(reviews) <= limit:
        return list(reviews)

    rng = Random(random_seed)
    by_rating: dict[int, list[CollectedReview]] = defaultdict(list)
    for review in reviews:
        by_rating[review.rating].append(review)

    for rating_reviews in by_rating.values():
        rng.shuffle(rating_reviews)

    selected: list[CollectedReview] = []
    ratings = sorted(by_rating)
    while len(selected) < limit and ratings:
        next_ratings: list[int] = []
        for rating in ratings:
            rating_reviews = by_rating[rating]
            if rating_reviews and len(selected) < limit:
                selected.append(rating_reviews.pop())
            if rating_reviews:
                next_ratings.append(rating)
        ratings = next_ratings

    return selected
