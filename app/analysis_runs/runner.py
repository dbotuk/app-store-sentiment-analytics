import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.analytics.metrics import calculate_metrics
from app.analytics.sentiment_rating import compare_sentiment_with_rating
from app.core.errors import NotFoundError
from app.db.models import AnalysisRunModel, ReviewModel, utc_now
from app.db.repositories import AnalysisRunRepository, CollectionRunRepository
from app.nlp.insights import disabled_insights, generate_insights
from app.nlp.keywords import extract_keywords_by_sentiment
from app.nlp.sentiment import analyze_sentiments
from app.processing.text_cleaner import clean_text
from app.reports.dashboard import save_dashboard_artifact

logger = logging.getLogger(__name__)


class AnalysisRunner:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.analysis_runs = AnalysisRunRepository(db)
        self.collection_runs = CollectionRunRepository(db)

    def run(self, analysis_run_id: UUID) -> None:
        analysis_run = self.analysis_runs.get(analysis_run_id)
        if analysis_run is None:
            logger.warning("Analysis run %s was not found.", analysis_run_id)
            return
        if analysis_run.status == "completed":
            logger.info("Analysis run %s is already completed.", analysis_run_id)
            return

        self._mark_running(analysis_run)
        try:
            collection_run_id = UUID(analysis_run.collection_run_id)
            collection_run = self.collection_runs.get(collection_run_id)
            if collection_run is None:
                raise NotFoundError(
                    code="COLLECTION_RUN_NOT_FOUND",
                    message=f"Collection run {collection_run_id} was not found.",
                )
            if collection_run.status != "completed":
                self._mark_failed(
                    analysis_run,
                    f"Collection run {collection_run_id} is not completed.",
                )
                return

            reviews = self.collection_runs.list_reviews(collection_run_id)
            if not reviews:
                self._mark_failed(analysis_run, "Collection run has no stored reviews.")
                return

            self._process_reviews(reviews)
            metrics = calculate_metrics(reviews)
            sentiment_rating = compare_sentiment_with_rating(reviews)
            keywords = extract_keywords_by_sentiment(reviews)
            insights = self._build_insights(
                analysis_run=analysis_run,
                reviews=reviews,
                metrics=metrics,
                sentiment_rating=sentiment_rating,
                keywords=keywords,
            )
            analysis_run.metrics_json = metrics
            analysis_run.sentiment_rating_alignment_json = sentiment_rating
            analysis_run.keywords_json = keywords
            analysis_run.insights_json = insights
            if analysis_run.dashboard_enabled:
                analysis_run.dashboard_path = save_dashboard_artifact(
                    analysis_run=analysis_run,
                    collection_run=collection_run,
                    reviews=reviews,
                )
            self._mark_completed(analysis_run)
        except Exception as exc:
            logger.exception("Unexpected analysis failure for run %s.", analysis_run.id)
            self._mark_failed(analysis_run, f"Unexpected analysis failure: {exc}")

    def _build_insights(
        self,
        *,
        analysis_run: AnalysisRunModel,
        reviews: list[ReviewModel],
        metrics: dict[str, object],
        sentiment_rating: dict[str, object],
        keywords: dict[str, object],
    ) -> dict[str, object]:
        if analysis_run.insight_provider == "disabled":
            return disabled_insights(review_count=len(reviews))

        analysis_run.insight_provider = "openai"
        return generate_insights(
            reviews=reviews,
            metrics=metrics,
            sentiment_rating=sentiment_rating,
            keywords=keywords,
            model=analysis_run.insight_model,
        )

    def _process_reviews(self, reviews: list[ReviewModel]) -> None:
        clean_texts: list[str] = []
        ratings: list[int] = []
        for review in reviews:
            review.clean_text = clean_text(f"{review.title or ''} {review.text}")
            clean_texts.append(review.clean_text)
            ratings.append(review.rating)

        sentiments = analyze_sentiments(clean_texts, ratings=ratings)
        for review, sentiment in zip(reviews, sentiments, strict=True):
            review.model_sentiment_label = sentiment.model_label
            review.model_sentiment_score = sentiment.model_score
            review.sentiment_label = sentiment.final_label
            review.sentiment_score = sentiment.final_score
            review.sentiment_rating_conflict = sentiment.rating_conflict
        self.db.flush()

    def _mark_running(self, analysis_run: AnalysisRunModel) -> None:
        analysis_run.status = "running"
        analysis_run.started_at = utc_now()
        analysis_run.error_message = None
        self.db.commit()

    def _mark_completed(self, analysis_run: AnalysisRunModel) -> None:
        analysis_run.status = "completed"
        analysis_run.completed_at = utc_now()
        self.db.commit()

    def _mark_failed(self, analysis_run: AnalysisRunModel, message: str) -> None:
        analysis_run.status = "failed"
        analysis_run.error_message = message
        analysis_run.completed_at = utc_now()
        self.db.commit()


def require_completed_analysis_run(
    db: Session,
    *,
    analysis_run_id: UUID,
) -> AnalysisRunModel:
    analysis_run = AnalysisRunRepository(db).get(analysis_run_id)
    if analysis_run is None:
        raise NotFoundError(
            code="ANALYSIS_RUN_NOT_FOUND",
            message=f"Analysis run {analysis_run_id} was not found.",
        )
    return analysis_run
