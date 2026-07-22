from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx

from app.core.config import settings


class AppStoreClientError(Exception):
    pass


@dataclass(frozen=True)
class CollectedReview:
    external_review_id: str
    app_id: str
    country: str
    title: str | None
    text: str
    rating: int
    author: str | None
    app_version: str | None
    review_created_at: datetime | None
    raw: dict[str, Any]


class AppStoreClient:
    def __init__(
        self,
        *,
        base_url: str = settings.app_store_base_url,
        timeout_seconds: float = settings.app_store_timeout_seconds,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def fetch_reviews(
        self,
        *,
        app_id: str,
        country: str,
        sort: str,
        max_pages: int = settings.app_store_max_pages,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[CollectedReview]:
        reviews: list[CollectedReview] = []
        seen_review_ids: set[str] = set()
        sort_value = self._sort_value(sort)

        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True) as client:
            for page in range(1, max_pages + 1):
                payload = self._fetch_page(
                    client=client,
                    app_id=app_id,
                    country=country,
                    sort=sort_value,
                    page=page,
                )
                page_reviews = self._parse_reviews(payload, app_id=app_id, country=country)
                new_reviews = [
                    review
                    for review in page_reviews
                    if review.external_review_id not in seen_review_ids
                ]
                if not new_reviews:
                    break

                reviews.extend(
                    review
                    for review in new_reviews
                    if self._matches_date_range(
                        review,
                        date_from=date_from,
                        date_to=date_to,
                    )
                )
                seen_review_ids.update(review.external_review_id for review in new_reviews)
                if self._should_stop_fetching(
                    new_reviews,
                    sort=sort_value,
                    date_from=date_from,
                ):
                    break

        return reviews

    def _fetch_page(
        self,
        *,
        client: httpx.Client,
        app_id: str,
        country: str,
        sort: str,
        page: int,
    ) -> dict[str, Any]:
        url = (
            f"{self.base_url}/{country}/rss/customerreviews/"
            f"page={page}/id={app_id}/sortby={sort}/json"
        )
        try:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AppStoreClientError(f"Failed to fetch App Store reviews: {exc}") from exc

        if not isinstance(payload, dict):
            raise AppStoreClientError("App Store response payload is not a JSON object.")
        return payload

    @classmethod
    def _parse_reviews(
        cls,
        payload: dict[str, Any],
        *,
        app_id: str,
        country: str,
    ) -> list[CollectedReview]:
        feed = payload.get("feed")
        if not isinstance(feed, dict):
            return []

        entries = feed.get("entry", [])
        if isinstance(entries, dict):
            entries = [entries]
        if not isinstance(entries, list):
            return []

        reviews: list[CollectedReview] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            review = cls._parse_review(entry, app_id=app_id, country=country)
            if review is not None:
                reviews.append(review)
        return reviews

    @classmethod
    def _parse_review(
        cls,
        entry: dict[str, Any],
        *,
        app_id: str,
        country: str,
    ) -> CollectedReview | None:
        external_review_id = cls._label(entry.get("id"))
        text = cls._label(entry.get("content"))
        rating_value = cls._label(entry.get("im:rating"))
        if external_review_id is None or text is None or rating_value is None:
            return None

        try:
            rating = int(rating_value)
        except ValueError:
            return None

        return CollectedReview(
            external_review_id=external_review_id,
            app_id=app_id,
            country=country,
            title=cls._label(entry.get("title")),
            text=text,
            rating=rating,
            author=cls._label(cls._dict_value(entry.get("author"), "name")),
            app_version=cls._label(entry.get("im:version")),
            review_created_at=cls._parse_datetime(cls._label(entry.get("updated"))),
            raw=entry,
        )

    @staticmethod
    def _sort_value(sort: str) -> str:
        sort_mapping = {
            "mostRecent": "mostrecent",
            "mostHelpful": "mosthelpful",
        }
        return sort_mapping.get(sort, sort.lower())

    @staticmethod
    def _matches_date_range(
        review: CollectedReview,
        *,
        date_from: date | None,
        date_to: date | None,
    ) -> bool:
        if date_from is None and date_to is None:
            return True
        if review.review_created_at is None:
            return False

        review_date = review.review_created_at.date()
        if date_from is not None and review_date < date_from:
            return False
        if date_to is not None and review_date > date_to:
            return False
        return True

    @staticmethod
    def _should_stop_fetching(
        reviews: list[CollectedReview],
        *,
        sort: str,
        date_from: date | None,
    ) -> bool:
        if sort != "mostrecent" or date_from is None:
            return False
        return any(
            review.review_created_at is not None
            and review.review_created_at.date() < date_from
            for review in reviews
        )

    @staticmethod
    def _dict_value(value: object, key: str) -> object:
        if not isinstance(value, dict):
            return None
        return value.get(key)

    @staticmethod
    def _label(value: object) -> str | None:
        if isinstance(value, dict):
            label = value.get("label")
            if isinstance(label, str):
                normalized = label.strip()
                return normalized or None
        if isinstance(value, str):
            normalized = value.strip()
            return normalized or None
        return None

    @staticmethod
    def _parse_datetime(value: str | None) -> datetime | None:
        if value is None:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
