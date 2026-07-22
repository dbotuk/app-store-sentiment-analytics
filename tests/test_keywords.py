from app.db.models import ReviewModel
from app.nlp.keywords import extract_keywords_by_sentiment


def test_extract_keywords_separates_positive_and_negative_sources() -> None:
    reviews = [
        ReviewModel(
            collection_run_id="collection",
            app_id="570060128",
            country="us",
            title="Great lessons",
            text="Great lessons and simple practice.",
            rating=5,
            clean_text="great lessons and simple practice",
            sentiment_label="positive",
        ),
        ReviewModel(
            collection_run_id="collection",
            app_id="570060128",
            country="us",
            title="Billing problem",
            text="Charged subscription and refund problem.",
            rating=1,
            clean_text="charged subscription and refund problem",
            sentiment_label="negative",
        ),
    ]

    result = extract_keywords_by_sentiment(reviews, top_n=5)

    positive = result["positive"]
    negative = result["negative"]
    assert isinstance(positive, dict)
    assert isinstance(negative, dict)
    assert positive["source_review_count"] == 1
    assert negative["source_review_count"] == 1
    assert any(term["phrase"] == "lessons" for term in positive["terms"])
    assert any(term["phrase"] == "refund" for term in negative["terms"])

