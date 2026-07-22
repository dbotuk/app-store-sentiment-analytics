from datetime import date
from typing import Any

import httpx

from app.collectors.app_store_client import AppStoreClient


def test_parse_reviews_from_app_store_payload() -> None:
    payload = {
        "feed": {
            "entry": [
                {
                    "author": {"name": {"label": "Reviewer"}},
                    "updated": {"label": "2026-07-11T05:29:16-07:00"},
                    "im:rating": {"label": "1"},
                    "im:version": {"label": "7.130.0"},
                    "id": {"label": "14289951357"},
                    "title": {"label": "Upgrades never notify you"},
                    "content": {
                        "label": "They never notify you before a charge.",
                        "attributes": {"type": "text"},
                    },
                }
            ]
        }
    }

    reviews = AppStoreClient._parse_reviews(payload, app_id="570060128", country="us")

    assert len(reviews) == 1
    review = reviews[0]
    assert review.external_review_id == "14289951357"
    assert review.app_id == "570060128"
    assert review.country == "us"
    assert review.title == "Upgrades never notify you"
    assert review.text == "They never notify you before a charge."
    assert review.rating == 1
    assert review.author == "Reviewer"
    assert review.app_version == "7.130.0"
    assert review.review_created_at is not None


def test_parse_reviews_skips_non_review_entries() -> None:
    payload = {
        "feed": {
            "entry": [
                {
                    "id": {"label": "app-metadata"},
                    "title": {"label": "App metadata entry"},
                }
            ]
        }
    }

    reviews = AppStoreClient._parse_reviews(payload, app_id="570060128", country="us")

    assert reviews == []


def test_fetch_reviews_filters_by_date_while_retrieving_pages() -> None:
    class PageClient(AppStoreClient):
        def __init__(self) -> None:
            super().__init__()
            self.pages_requested: list[int] = []

        def _fetch_page(
            self,
            *,
            client: httpx.Client,
            app_id: str,
            country: str,
            sort: str,
            page: int,
        ) -> dict[str, Any]:
            self.pages_requested.append(page)
            return {
                1: _payload(
                    [
                        _entry("too-new", "2026-01-21T10:00:00+00:00"),
                    ]
                ),
                2: _payload(
                    [
                        _entry("inside", "2026-01-20T10:00:00+00:00"),
                        _entry("too-old", "2026-01-09T10:00:00+00:00"),
                    ]
                ),
            }.get(page, _payload([]))

    client = PageClient()

    reviews = client.fetch_reviews(
        app_id="570060128",
        country="us",
        sort="mostRecent",
        max_pages=5,
        date_from=date(2026, 1, 10),
        date_to=date(2026, 1, 20),
    )

    assert client.pages_requested == [1, 2]
    assert [review.external_review_id for review in reviews] == ["inside"]


def _payload(entries: list[dict[str, object]]) -> dict[str, object]:
    return {"feed": {"entry": entries}}


def _entry(review_id: str, updated: str) -> dict[str, object]:
    return {
        "author": {"name": {"label": "Reviewer"}},
        "updated": {"label": updated},
        "im:rating": {"label": "5"},
        "im:version": {"label": "1.0.0"},
        "id": {"label": review_id},
        "title": {"label": f"Title {review_id}"},
        "content": {
            "label": f"Text {review_id}",
            "attributes": {"type": "text"},
        },
    }
