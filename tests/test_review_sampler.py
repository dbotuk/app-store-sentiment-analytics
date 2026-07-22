from app.collectors.app_store_client import CollectedReview
from app.collectors.review_sampler import sample_reviews


def _review(review_id: str, rating: int) -> CollectedReview:
    return CollectedReview(
        external_review_id=review_id,
        app_id="570060128",
        country="us",
        title=None,
        text=f"Review {review_id}",
        rating=rating,
        author=None,
        app_version=None,
        review_created_at=None,
        raw={},
    )


def test_latest_sampling_keeps_original_order() -> None:
    reviews = [_review("1", 5), _review("2", 4), _review("3", 3)]

    sampled = sample_reviews(reviews, strategy="LATEST", limit=2)

    assert [review.external_review_id for review in sampled] == ["1", "2"]


def test_random_sampling_is_reproducible() -> None:
    reviews = [_review(str(index), 5) for index in range(10)]

    first_sample = sample_reviews(
        reviews,
        strategy="RANDOM",
        limit=4,
        random_seed=42,
    )
    second_sample = sample_reviews(
        reviews,
        strategy="RANDOM",
        limit=4,
        random_seed=42,
    )

    assert [review.external_review_id for review in first_sample] == [
        review.external_review_id for review in second_sample
    ]


def test_balanced_sampling_pulls_from_multiple_ratings() -> None:
    reviews = [
        _review("1-star-1", 1),
        _review("1-star-2", 1),
        _review("5-star-1", 5),
        _review("5-star-2", 5),
    ]

    sampled = sample_reviews(
        reviews,
        strategy="BALANCED",
        limit=2,
        random_seed=42,
    )

    assert {review.rating for review in sampled} == {1, 5}

