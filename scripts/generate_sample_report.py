from __future__ import annotations

import argparse
import shutil
from datetime import date
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.analysis_runs.runner import AnalysisRunner
from app.collections.runner import CollectionRunner
from app.db.models import AnalysisRunModel, Base, ReviewCollectionRunModel


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a sample App Store review report.")
    parser.add_argument("--app-id", default="570060128")
    parser.add_argument("--country", default="us")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--sort", default="mostRecent")
    parser.add_argument("--sampling", default="RANDOM")
    parser.add_argument("--random-seed", type=int, default=42)
    parser.add_argument("--date-from", type=date.fromisoformat)
    parser.add_argument("--date-to", type=date.fromisoformat)
    parser.add_argument("--insight-model")
    args = parser.parse_args()

    artifacts_dir = Path("artifacts")
    reports_dir = Path("reports")
    artifacts_dir.mkdir(exist_ok=True)
    reports_dir.mkdir(exist_ok=True)

    db_path = artifacts_dir / "sample_report.sqlite3"
    if db_path.exists():
        db_path.unlink()

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with session_local() as db:
        collection_run = ReviewCollectionRunModel(
            status="queued",
            app_id=args.app_id,
            country=args.country.lower(),
            requested_limit=args.limit,
            sort=args.sort,
            sampling=args.sampling,
            random_seed=args.random_seed,
            date_from=args.date_from,
            date_to=args.date_to,
            warnings_json=[],
        )
        db.add(collection_run)
        db.commit()
        db.refresh(collection_run)

        CollectionRunner(db).run(UUID(collection_run.id))
        db.refresh(collection_run)
        if collection_run.status != "completed":
            raise RuntimeError(f"Collection failed: {collection_run.error_message}")

        analysis_run = AnalysisRunModel(
            collection_run_id=collection_run.id,
            status="queued",
            sentiment_model="transformer_sentiment",
            insight_provider="openai",
            insight_model=args.insight_model,
            dashboard_enabled=True,
        )
        db.add(analysis_run)
        db.commit()
        db.refresh(analysis_run)

        AnalysisRunner(db).run(UUID(analysis_run.id))
        db.refresh(analysis_run)
        if analysis_run.status != "completed":
            raise RuntimeError(f"Analysis failed: {analysis_run.error_message}")

        dashboard_source = Path(analysis_run.dashboard_path or "")
        dashboard_target = reports_dir / "sample_dashboard.html"
        if dashboard_source.exists():
            shutil.copyfile(dashboard_source, dashboard_target)

        report_path = reports_dir / "sample_report.md"
        report_path.write_text(
            _render_report(
                app_id=args.app_id,
                country=args.country.lower(),
                collection_run=collection_run,
                analysis_run=analysis_run,
                dashboard_path=dashboard_target,
            ),
            encoding="utf-8",
        )
        print(f"Wrote {report_path}")
        print(f"Wrote {dashboard_target}")


def _render_report(
    *,
    app_id: str,
    country: str,
    collection_run: ReviewCollectionRunModel,
    analysis_run: AnalysisRunModel,
    dashboard_path: Path,
) -> str:
    metrics = analysis_run.metrics_json or {}
    sentiment_rating = analysis_run.sentiment_rating_alignment_json or {}
    keywords = analysis_run.keywords_json or {}
    insights = analysis_run.insights_json or {}
    return "\n".join(
        [
            "# Sample App Store Review Analysis Report",
            "",
            f"- App ID: `{app_id}`",
            f"- Country: `{country}`",
            f"- Stored reviews: `{collection_run.stored_count}`",
            f"- Average rating: `{metrics.get('average_rating')}`",
            "- Dashboard: [`sample_dashboard.html`](sample_dashboard.html)",
            "",
            "## Sentiment vs Rating",
            "",
            f"- Alignment rate: `{_alignment_rate(sentiment_rating)}%`",
            f"- Conflict count: `{_conflict_count(sentiment_rating)}`",
            "",
            "### Alignment by Sentiment",
            "",
            _per_sentiment_alignment_lines(sentiment_rating),
            "",
            "## Top Positive Keywords",
            "",
            _keyword_lines(keywords, "positive"),
            "",
            "## Top Negative Keywords",
            "",
            _keyword_lines(keywords, "negative"),
            "",
            "## Insights",
            "",
            str(insights.get("summary", "")),
            "",
            "### Strengths",
            "",
            _insight_lines(insights, "strengths"),
            "",
            "### Weaknesses",
            "",
            _insight_lines(insights, "weaknesses"),
            "",
            "## Local Artifact",
            "",
            f"The interactive dashboard was generated at `{dashboard_path}`.",
            "",
            "## Expansion Points",
            "",
            "- Add positive/negative topic modeling as a future analysis extension.",
            "- Compare topic trends across multiple `ReviewCollectionRun` snapshots.",
            "- Use an LLM to turn metric and keyword evidence into a longer product narrative.",
            "",
        ]
    )


def _alignment_rate(sentiment_rating: dict[str, object]) -> object:
    alignment = sentiment_rating.get("alignment", {})
    return alignment.get("alignment_rate") if isinstance(alignment, dict) else None


def _conflict_count(sentiment_rating: dict[str, object]) -> object:
    alignment = sentiment_rating.get("alignment", {})
    return alignment.get("conflict_count") if isinstance(alignment, dict) else None


def _per_sentiment_alignment_lines(sentiment_rating: dict[str, object]) -> str:
    per_sentiment = sentiment_rating.get("per_sentiment_alignment", {})
    if not isinstance(per_sentiment, dict) or not per_sentiment:
        return "- No per-sentiment alignment data."
    lines = []
    for label in ["positive", "neutral", "negative"]:
        bucket = per_sentiment.get(label, {})
        if not isinstance(bucket, dict):
            continue
        lines.append(
            f"- `{label}`: {bucket.get('alignment_rate')}% "
            f"({bucket.get('aligned_count')}/{bucket.get('total_count')} aligned)"
        )
    return "\n".join(lines) if lines else "- No per-sentiment alignment data."


def _keyword_lines(keywords: dict[str, object], group: str) -> str:
    group_value = keywords.get(group, {})
    terms = group_value.get("terms", []) if isinstance(group_value, dict) else []
    if not isinstance(terms, list) or not terms:
        return "- No keywords detected."
    lines = []
    for term in terms[:10]:
        if isinstance(term, dict):
            lines.append(f"- `{term.get('phrase')}`: {term.get('count')}")
    return "\n".join(lines)


def _insight_lines(insights: dict[str, object], group: str) -> str:
    values = insights.get(group, [])
    if not isinstance(values, list) or not values:
        return "- None detected."
    lines = []
    for item in values:
        if not isinstance(item, dict):
            continue
        priority = item.get("priority")
        prefix = f" [{priority}]" if priority else ""
        lines.append(f"- **{item.get('area')}**{prefix}: {item.get('evidence')}")
        recommendation = item.get("recommendation")
        if recommendation:
            lines.append(f"  Recommendation: {recommendation}")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
