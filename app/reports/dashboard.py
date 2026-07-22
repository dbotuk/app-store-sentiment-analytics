import json
from html import escape
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.db.models import AnalysisRunModel, ReviewCollectionRunModel, ReviewModel
from app.reports.charts import distribution_rows, keyword_rows


def save_dashboard_artifact(
    *,
    analysis_run: AnalysisRunModel,
    collection_run: ReviewCollectionRunModel,
    reviews: list[ReviewModel],
    output_dir: Path | None = None,
) -> str:
    dashboard_dir = output_dir or Path(settings.artifacts_dir) / "dashboards"
    dashboard_dir.mkdir(parents=True, exist_ok=True)
    dashboard_path = dashboard_dir / f"review_analysis_{analysis_run.id}.html"
    dashboard_path.write_text(
        render_dashboard_html(
            analysis_run=analysis_run,
            collection_run=collection_run,
            reviews=reviews,
        ),
        encoding="utf-8",
    )
    return str(dashboard_path)


def render_dashboard_html(
    *,
    analysis_run: AnalysisRunModel,
    collection_run: ReviewCollectionRunModel,
    reviews: list[ReviewModel],
) -> str:
    payload = build_dashboard_payload(
        analysis_run=analysis_run,
        collection_run=collection_run,
        reviews=reviews,
    )
    return _html_template(payload)


def build_dashboard_payload(
    *,
    analysis_run: AnalysisRunModel,
    collection_run: ReviewCollectionRunModel,
    reviews: list[ReviewModel],
) -> dict[str, Any]:
    metrics = analysis_run.metrics_json or {}
    keywords = analysis_run.keywords_json or {}
    insights = analysis_run.insights_json or {}
    sentiment_rating = analysis_run.sentiment_rating_alignment_json or {}
    return {
        "meta": {
            "app_id": collection_run.app_id,
            "country": collection_run.country,
            "collection_run_id": collection_run.id,
            "analysis_run_id": analysis_run.id,
            "review_count": len(reviews),
            "average_rating": metrics.get("average_rating"),
            "date_from": _optional_iso_date(collection_run.date_from),
            "date_to": _optional_iso_date(collection_run.date_to),
        },
        "metrics": {
            "rating_distribution": distribution_rows(
                _dict_value(metrics, "rating_distribution")
            ),
            "sentiment_distribution": distribution_rows(
                _dict_value(metrics, "sentiment_distribution")
            ),
            "alignment": sentiment_rating.get("alignment", {}),
            "per_sentiment_alignment": sentiment_rating.get("per_sentiment_alignment", {}),
            "matrix": sentiment_rating.get("matrix", {}),
        },
        "keywords": {
            "positive": _keyword_group_payload(keywords, "positive"),
            "negative": _keyword_group_payload(keywords, "negative"),
        },
        "insights": insights,
        "reviews": [
            {
                "title": review.title,
                "text": review.text,
                "rating": review.rating,
                "sentiment": review.sentiment_label,
                "model_sentiment": review.model_sentiment_label,
                "review_created_at": _optional_iso_date(review.review_created_at),
            }
            for review in reviews[:100]
        ],
    }


def _dict_value(payload: dict[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key, {})
    return value if isinstance(value, dict) else {}


def _keyword_group_payload(keywords: dict[str, Any], group: str) -> dict[str, Any]:
    group_value = keywords.get(group, {})
    source_review_count = 0
    if isinstance(group_value, dict):
        try:
            source_review_count = int(group_value.get("source_review_count", 0))
        except (TypeError, ValueError):
            source_review_count = 0
    return {
        "source_review_count": source_review_count,
        "terms": keyword_rows(keywords, group),
    }


def _optional_iso_date(value: object) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)


def _html_template(payload: dict[str, Any]) -> str:
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title = escape(f"App Store Review Dashboard - {payload['meta']['app_id']}")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f7f8fb;
      --panel: #ffffff;
      --text: #18202f;
      --muted: #637083;
      --line: #d9dee8;
      --positive: #247a55;
      --neutral: #8a6d1d;
      --negative: #b03a36;
      --accent: #1f5eff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system,
        BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    header {{
      padding: 28px 32px 18px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
    }}
    h1 {{ margin: 0 0 8px; font-size: 28px; line-height: 1.2; }}
    h2 {{ margin: 0 0 14px; font-size: 18px; }}
    h3 {{ margin: 0 0 8px; font-size: 15px; }}
    .muted {{ color: var(--muted); }}
    main {{ padding: 24px 32px 40px; }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(12, 1fr);
      gap: 16px;
      max-width: 1280px;
      margin: 0 auto;
    }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
      min-width: 0;
    }}
    .span-3 {{ grid-column: span 3; }}
    .span-4 {{ grid-column: span 4; }}
    .span-6 {{ grid-column: span 6; }}
    .span-8 {{ grid-column: span 8; }}
    .span-12 {{ grid-column: span 12; }}
    .kpi {{ font-size: 30px; font-weight: 700; margin-top: 8px; }}
    .filter-state {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }}
    .filter-list {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .filter-chip {{
      border: 1px solid var(--line);
      background: #fbfcff;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 13px;
      color: inherit;
      cursor: pointer;
    }}
    .clear-button {{
      border: 1px solid var(--line);
      background: var(--panel);
      border-radius: 6px;
      padding: 7px 10px;
      cursor: pointer;
    }}
    .bar-row {{
      display: grid;
      grid-template-columns: 86px 1fr 70px;
      gap: 10px;
      align-items: center;
      margin: 9px 0;
      font-size: 13px;
    }}
    button.bar-row {{
      width: 100%;
      border: 0;
      padding: 0;
      color: inherit;
      background: transparent;
      text-align: left;
      cursor: pointer;
    }}
    button.bar-row.is-selected {{
      color: var(--accent);
      font-weight: 600;
    }}
    .bar-track {{
      display: block;
      height: 12px;
      background: #edf0f5;
      border-radius: 999px;
      overflow: hidden;
    }}
    .bar-fill {{ display: block; height: 100%; background: var(--accent); }}
    .sentiment-positive {{ background: var(--positive); }}
    .sentiment-neutral {{ background: var(--neutral); }}
    .sentiment-negative {{ background: var(--negative); }}
    .pie-layout {{
      display: grid;
      grid-template-columns: minmax(180px, 240px) 1fr;
      gap: 16px;
      align-items: center;
    }}
    .pie-chart {{
      width: 100%;
      max-width: 240px;
      aspect-ratio: 1;
      display: block;
    }}
    .pie-legend {{
      display: grid;
      gap: 9px;
      font-size: 13px;
    }}
    .legend-row {{
      display: grid;
      grid-template-columns: 12px 1fr auto;
      gap: 8px;
      align-items: center;
    }}
    button.legend-row {{
      width: 100%;
      border: 0;
      padding: 0;
      color: inherit;
      background: transparent;
      text-align: left;
      cursor: pointer;
    }}
    button.legend-row.is-selected {{
      color: var(--accent);
      font-weight: 600;
    }}
    .legend-swatch {{
      width: 12px;
      height: 12px;
      border-radius: 999px;
    }}
    .pie-slice {{ cursor: pointer; }}
    .pie-slice.is-selected {{
      filter: drop-shadow(0 0 4px rgba(31, 94, 255, 0.45));
    }}
    .keyword-layout {{
      display: grid;
      grid-template-columns: minmax(0, 1.25fr) minmax(280px, 0.75fr);
      gap: 18px;
      align-items: start;
    }}
    .word-cloud {{
      width: 100%;
      min-height: 280px;
      display: block;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fbfcff;
    }}
    .cloud-word {{
      cursor: pointer;
      font-weight: 700;
      paint-order: stroke;
      stroke: #fbfcff;
      stroke-width: 3px;
      stroke-linejoin: round;
    }}
    .cloud-word:hover {{ text-decoration: underline; }}
    .cloud-default {{ fill: var(--accent); }}
    .cloud-positive {{ fill: var(--positive); }}
    .cloud-neutral {{ fill: var(--neutral); }}
    .cloud-negative {{ fill: var(--negative); }}
    .cloud-empty {{
      font-size: 14px;
      fill: var(--muted);
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 9px 8px; border-bottom: 1px solid var(--line); text-align: left; }}
    th {{ color: var(--muted); font-weight: 600; }}
    .keyword-button {{
      border: 0;
      padding: 0;
      color: var(--accent);
      background: transparent;
      cursor: pointer;
      font: inherit;
    }}
    .keyword-button:hover {{ text-decoration: underline; }}
    .insight-columns {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
      align-items: start;
    }}
    .insight-column h3 {{ margin-top: 0; }}
    .insight-list {{ display: grid; gap: 10px; }}
    .insight {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fbfcff;
    }}
    .priority {{
      display: inline-flex;
      align-items: center;
      border-radius: 999px;
      padding: 2px 8px;
      font-size: 12px;
      border: 1px solid var(--line);
      color: var(--muted);
    }}
    input {{
      width: 100%;
      padding: 10px 12px;
      border: 1px solid var(--line);
      border-radius: 6px;
      font-size: 14px;
    }}
    .review {{
      padding: 12px 0;
      border-bottom: 1px solid var(--line);
    }}
    .review:last-child {{ border-bottom: 0; }}
    @media (max-width: 900px) {{
      main, header {{ padding-left: 16px; padding-right: 16px; }}
      .span-3, .span-4, .span-6, .span-8, .span-12 {{ grid-column: span 12; }}
      .pie-layout, .keyword-layout, .insight-columns {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>App Store Review Dashboard</h1>
    <div class="muted" id="subtitle"></div>
  </header>
  <main>
    <section class="grid">
      <div class="panel span-12">
        <div class="filter-state">
          <div class="filter-list">
            <strong>Current scope</strong>
            <span id="filter-summary" class="muted"></span>
          </div>
          <button id="clear-filters" class="clear-button" type="button">Clear filters</button>
        </div>
      </div>

      <div class="panel span-12">
        <h2>Insights</h2>
        <p class="muted" id="summary"></p>
        <div class="insight-columns">
          <div class="insight-column">
            <h3>Strengths</h3>
            <div class="insight-list" id="strengths"></div>
          </div>
          <div class="insight-column">
            <h3>Weaknesses</h3>
            <div class="insight-list" id="weaknesses"></div>
          </div>
        </div>
      </div>

      <div class="panel span-3">
        <h2>Total reviews</h2><div class="kpi" id="kpi-reviews"></div>
      </div>
      <div class="panel span-3">
        <h2>Average rating</h2><div class="kpi" id="kpi-rating"></div>
      </div>
      <div class="panel span-3">
        <h2>Alignment rate</h2><div class="kpi" id="kpi-alignment"></div>
      </div>
      <div class="panel span-3">
        <h2>Negative sentiment</h2><div class="kpi" id="kpi-negative"></div>
      </div>

      <div class="panel span-6">
        <h2>Rating Distribution</h2>
        <div id="rating-chart"></div>
      </div>
      <div class="panel span-6">
        <h2>Sentiment Distribution</h2>
        <div class="pie-layout">
          <svg id="sentiment-pie" class="pie-chart" viewBox="0 0 220 220"
               role="img" aria-label="Sentiment distribution pie chart"></svg>
          <div id="sentiment-legend" class="pie-legend"></div>
        </div>
      </div>

      <div class="panel span-12">
        <div class="keyword-layout">
          <div>
            <h2>Keyword Word Cloud</h2>
            <svg id="word-cloud" class="word-cloud" viewBox="0 0 760 300"
                 role="img" aria-label="Keyword word cloud"></svg>
            <p class="muted" id="word-cloud-selection"></p>
          </div>
          <div>
            <h2>Keyword Table</h2>
            <div id="keyword-table"></div>
          </div>
        </div>
      </div>

      <div class="panel span-12">
        <h2>Review Explorer</h2>
        <input id="review-search" placeholder="Filter reviews by text, title, rating, or sentiment">
        <div id="review-list"></div>
      </div>
    </section>
  </main>
  <script>
    const data = {data_json};
    const allReviews = data.reviews || [];
    const state = {{
      rating: null,
      sentiment: null,
      keyword: null,
      search: "",
    }};
    const ratingLabels = ["1", "2", "3", "4", "5"];
    const sentimentLabels = ["positive", "neutral", "negative"];
    const stopWords = new Set([
      "about", "after", "again", "also", "and", "any", "are", "because", "been",
      "but", "can", "cant", "could", "did", "didnt", "does", "doesnt", "doing",
      "dont", "for", "from", "get", "got", "had", "has", "have", "having",
      "her", "him", "his", "how", "into", "its", "just", "like", "more",
      "not", "now", "off", "one", "only", "our", "out", "really", "she",
      "some", "than", "that", "the", "their", "them", "then", "there", "they",
      "this", "too", "use", "used", "using", "very", "was", "way", "were",
      "what", "when", "where", "who", "why", "will", "with", "would", "you",
      "your"
    ]);

    function pct(value) {{ return `${{Number(value || 0).toFixed(1)}}%`; }}

    function round(value, digits = 2) {{
      const factor = 10 ** digits;
      return Math.round(Number(value || 0) * factor) / factor;
    }}

    function searchableReviewText(review) {{
      return [
        review.title || "",
        review.text || "",
        review.rating || "",
        review.sentiment || ""
      ].join(" ").toLowerCase();
    }}

    function filteredReviews() {{
      return allReviews.filter(review => {{
        if (state.rating && Number(review.rating) !== Number(state.rating)) return false;
        if (state.sentiment && String(review.sentiment || "neutral") !== state.sentiment) {{
          return false;
        }}
        const searchable = searchableReviewText(review);
        if (state.keyword && !searchable.includes(state.keyword.toLowerCase())) return false;
        if (state.search && !searchable.includes(state.search.toLowerCase())) return false;
        return true;
      }});
    }}

    function hasActiveFilters() {{
      return Boolean(state.rating || state.sentiment || state.keyword || state.search);
    }}

    function generalMetrics() {{
      const fallback = calculateMetrics(allReviews);
      const metricPayload = data.metrics || {{}};
      return {{
        total_reviews: data.meta.review_count ?? fallback.total_reviews,
        average_rating: data.meta.average_rating ?? fallback.average_rating,
        rating_distribution: normalizeDistributionRows(
          metricPayload.rating_distribution,
          ratingLabels,
          fallback.rating_distribution
        ),
        sentiment_distribution: normalizeDistributionRows(
          metricPayload.sentiment_distribution,
          sentimentLabels,
          fallback.sentiment_distribution
        ),
        alignment: metricPayload.alignment || fallback.alignment,
      }};
    }}

    function normalizeDistributionRows(rows, labels, fallbackRows) {{
      if (!Array.isArray(rows) || !rows.length) return fallbackRows;
      const byLabel = Object.fromEntries(rows.map(row => [String(row.label), row]));
      const total = rows.reduce((sum, row) => sum + Number(row.count || 0), 0);
      return labels.map(label => {{
        const row = byLabel[label] || {{label, count: 0, percentage: 0}};
        const count = Number(row.count || 0);
        return {{
          label,
          count,
          percentage: total ? round((count / total) * 100, 2) : Number(row.percentage || 0),
        }};
      }});
    }}

    function calculateMetrics(reviews) {{
      const total = reviews.length;
      const ratingCounts = Object.fromEntries(ratingLabels.map(label => [label, 0]));
      const sentimentCounts = Object.fromEntries(sentimentLabels.map(label => [label, 0]));
      let ratingSum = 0;
      let alignedCount = 0;

      reviews.forEach(review => {{
        const rating = Number(review.rating || 0);
        const ratingLabel = String(rating);
        const sentiment = String(review.sentiment || "neutral");
        if (ratingCounts[ratingLabel] !== undefined) ratingCounts[ratingLabel] += 1;
        if (sentimentCounts[sentiment] !== undefined) sentimentCounts[sentiment] += 1;
        ratingSum += rating;
        if (isAlignedWithRating(rating, sentiment)) alignedCount += 1;
      }});

      return {{
        total_reviews: total,
        average_rating: total ? round(ratingSum / total, 2) : null,
        rating_distribution: distributionRows(ratingLabels, ratingCounts, total),
        sentiment_distribution: distributionRows(sentimentLabels, sentimentCounts, total),
        alignment: {{
          aligned_count: alignedCount,
          conflict_count: total - alignedCount,
          alignment_rate: total ? round((alignedCount / total) * 100, 2) : 0,
        }},
      }};
    }}

    function distributionRows(labels, counts, total) {{
      return labels.map(label => {{
        const count = Number(counts[label] || 0);
        return {{
          label,
          count,
          percentage: total ? round((count / total) * 100, 2) : 0,
        }};
      }});
    }}

    function isAlignedWithRating(rating, sentiment) {{
      const normalized = String(sentiment || "neutral");
      if (rating >= 4) return normalized === "positive";
      if (rating <= 2) return normalized === "negative";
      return normalized === "neutral";
    }}

    function calculateKeywords(reviews) {{
      return {{
        positive: buildKeywordTerms(reviews, review => {{
          const sentiment = String(review.sentiment || "neutral");
          return sentiment === "positive";
        }}),
        negative: buildKeywordTerms(reviews, review => {{
          const sentiment = String(review.sentiment || "neutral");
          return sentiment === "negative";
        }}),
      }};
    }}

    function calculateScopeKeywords(reviews) {{
      return buildKeywordTerms(reviews, () => true);
    }}

    function buildKeywordTerms(reviews, predicate) {{
      const sourceReviews = reviews.filter(predicate);
      const counts = new Map();

      sourceReviews.forEach(review => {{
        tokenize(`${{review.title || ""}} ${{review.text || ""}}`).forEach(token => {{
          counts.set(token, (counts.get(token) || 0) + 1);
        }});
      }});

      const terms = Array.from(counts.entries())
        .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
        .slice(0, 40)
        .map(([phrase, count]) => ({{
          phrase,
          count,
          score: sourceReviews.length ? round(count / sourceReviews.length, 3) : 0,
        }}));

      return {{
        source_review_count: sourceReviews.length,
        terms,
      }};
    }}

    function tokenize(text) {{
      return (text.toLowerCase().match(/[a-z0-9][a-z0-9'-]*/g) || [])
        .map(token => token.replace(/^'+|'+$/g, ""))
        .filter(token => token.length > 2 && !stopWords.has(token) && !/^\\d+$/.test(token));
    }}

    function renderDashboard() {{
      const isFiltered = hasActiveFilters();
      const reviews = filteredReviews();
      const metrics = isFiltered ? calculateMetrics(reviews) : generalMetrics();
      const scopeKeywords = calculateScopeKeywords(reviews);

      document.getElementById("kpi-reviews").textContent = metrics.total_reviews;
      document.getElementById("kpi-rating").textContent = metrics.average_rating ?? "n/a";
      document.getElementById("kpi-alignment").textContent = pct(metrics.alignment.alignment_rate);
      document.getElementById("kpi-negative").textContent =
        pct(distributionPercentage(metrics.sentiment_distribution, "negative"));

      renderFilterSummary(reviews.length);
      renderBars("rating-chart", metrics.rating_distribution);
      renderSentimentPie("sentiment-pie", "sentiment-legend", metrics.sentiment_distribution);
      renderKeywordVisuals(scopeKeywords);
      renderInsights(data.insights || {{}});
      renderReviews(reviews);
    }}

    function renderBars(targetId, rows) {{
      const target = document.getElementById(targetId);
      target.innerHTML = rows.map(row => `
        <button class="bar-row ${{String(state.rating) === String(row.label) ? "is-selected" : ""}}"
                type="button" data-rating="${{row.label}}">
          <span>${{row.label}}</span>
          <span class="bar-track">
            <span class="bar-fill" style="width:${{Number(row.percentage || 0)}}%"></span>
          </span>
          <span>${{row.count}} · ${{pct(row.percentage)}}</span>
        </button>`).join("");
      target.querySelectorAll("[data-rating]").forEach(button => {{
        button.addEventListener("click", () => {{
          const selected = button.dataset.rating || null;
          state.rating = state.rating === selected ? null : selected;
          renderDashboard();
        }});
      }});
    }}

    function sentimentColor(label) {{
      const normalized = String(label || "").toLowerCase();
      if (normalized === "positive") return "var(--positive)";
      if (normalized === "negative") return "var(--negative)";
      return "var(--neutral)";
    }}

    function renderSentimentPie(targetId, legendId, rows) {{
      const svg = document.getElementById(targetId);
      const legend = document.getElementById(legendId);
      const values = (rows || []).filter(row => Number(row.count || 0) > 0);
      const total = values.reduce((sum, row) => sum + Number(row.count || 0), 0);
      svg.innerHTML = "";
      if (!total) {{
        const empty = document.createElementNS("http://www.w3.org/2000/svg", "text");
        empty.setAttribute("x", "110");
        empty.setAttribute("y", "110");
        empty.setAttribute("text-anchor", "middle");
        empty.setAttribute("dominant-baseline", "central");
        empty.setAttribute("class", "cloud-empty");
        empty.textContent = "No sentiment data";
        svg.appendChild(empty);
        legend.innerHTML = "";
        return;
      }}

      let start = -Math.PI / 2;
      values.forEach(row => {{
        const value = Number(row.count || 0);
        const end = start + (value / total) * Math.PI * 2;
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        path.setAttribute("d", pieSlicePath(110, 110, 92, start, end));
        path.setAttribute("fill", sentimentColor(row.label));
        path.setAttribute("stroke", "var(--panel)");
        path.setAttribute("stroke-width", "2");
        path.setAttribute(
          "class",
          `pie-slice ${{state.sentiment === row.label ? "is-selected" : ""}}`
        );
        path.dataset.sentiment = row.label;
        path.setAttribute(
          "aria-label",
          `${{row.label}}: ${{row.count}} reviews, ${{pct(row.percentage)}}`
        );
        path.addEventListener("click", () => {{
          state.sentiment = state.sentiment === row.label ? null : row.label;
          renderDashboard();
        }});
        svg.appendChild(path);
        start = end;
      }});

      legend.innerHTML = (rows || []).map(row => `
        <button class="legend-row ${{state.sentiment === row.label ? "is-selected" : ""}}"
                type="button" data-sentiment="${{row.label}}">
          <span class="legend-swatch" style="background:${{sentimentColor(row.label)}}"></span>
          <span>${{row.label}}</span>
          <strong>${{row.count}} · ${{pct(row.percentage)}}</strong>
        </button>
      `).join("");
      legend.querySelectorAll("[data-sentiment]").forEach(button => {{
        button.addEventListener("click", () => {{
          const selected = button.dataset.sentiment || null;
          state.sentiment = state.sentiment === selected ? null : selected;
          renderDashboard();
        }});
      }});
    }}

    function pieSlicePath(cx, cy, radius, start, end) {{
      if (end - start >= Math.PI * 2 - 0.0001) {{
        return [
          `M ${{cx}} ${{cy - radius}}`,
          `A ${{radius}} ${{radius}} 0 1 1 ${{cx - 0.01}} ${{cy - radius}}`,
          `L ${{cx}} ${{cy}} Z`
        ].join(" ");
      }}
      const x1 = cx + radius * Math.cos(start);
      const y1 = cy + radius * Math.sin(start);
      const x2 = cx + radius * Math.cos(end);
      const y2 = cy + radius * Math.sin(end);
      const largeArc = end - start > Math.PI ? 1 : 0;
      return [
        `M ${{cx}} ${{cy}}`,
        `L ${{x1}} ${{y1}}`,
        `A ${{radius}} ${{radius}} 0 ${{largeArc}} 1 ${{x2}} ${{y2}}`,
        "Z"
      ].join(" ");
    }}

    function renderKeywordVisuals(keywords) {{
      renderKeywordTable(keywords);
      renderWordCloud(keywords);
    }}

    function renderKeywordTable(keywords) {{
      const rows = keywords.terms || [];
      const tableHtml = table(
        ["Phrase", "Count", "Score"],
        rows.map(row => [
          `<button class="keyword-button" type="button" ` +
            `data-keyword="${{escapeHtml(row.phrase)}}">` +
            `${{escapeHtml(row.phrase)}}</button>`,
          row.count,
          row.score,
        ])
      );
      const target = document.getElementById("keyword-table");
      target.innerHTML = tableHtml;
      target.querySelectorAll("[data-keyword]").forEach(button => {{
        button.addEventListener("click", () => selectKeyword(button.dataset.keyword || ""));
      }});
    }}

    function renderWordCloud(keywords) {{
      const svg = document.getElementById("word-cloud");
      const selection = document.getElementById("word-cloud-selection");
      const rows = (keywords.terms || [])
        .filter(row => row.phrase && Number(row.count || 0) > 0)
        .slice(0, 45);
      const width = 760;
      const height = 300;
      svg.innerHTML = "";
      selection.textContent = state.keyword
        ? `Keyword filter: ${{state.keyword}}`
        : rows.length
          ? `${{keywords.source_review_count}} reviews in current scope`
          : "No keywords available for current scope.";

      if (!rows.length) {{
        const empty = document.createElementNS("http://www.w3.org/2000/svg", "text");
        empty.setAttribute("x", String(width / 2));
        empty.setAttribute("y", String(height / 2));
        empty.setAttribute("text-anchor", "middle");
        empty.setAttribute("dominant-baseline", "central");
        empty.setAttribute("class", "cloud-empty");
        empty.textContent = "No keywords available";
        svg.appendChild(empty);
        return;
      }}

      const counts = rows.map(row => Number(row.count || 0));
      const minCount = Math.min(...counts);
      const maxCount = Math.max(...counts);
      const placed = [];

      rows.forEach((row, index) => {{
        const fontSize = wordFontSize(Number(row.count || 0), minCount, maxCount);
        const textWidth = estimateWordWidth(String(row.phrase), fontSize);
        const textHeight = fontSize * 1.15;
        const point = placeWord(index, textWidth, textHeight, placed, width, height);
        if (!point) return;

        const word = document.createElementNS("http://www.w3.org/2000/svg", "text");
        word.setAttribute("x", String(point.x));
        word.setAttribute("y", String(point.y));
        word.setAttribute("text-anchor", "middle");
        word.setAttribute("dominant-baseline", "central");
        word.setAttribute("font-size", String(fontSize));
        word.setAttribute("class", `cloud-word ${{keywordCloudClass()}}`);
        word.setAttribute("aria-label", `${{row.phrase}}, ${{row.count}} mentions`);
        word.textContent = row.phrase;
        word.addEventListener("click", () => selectKeyword(String(row.phrase)));
        svg.appendChild(word);
      }});
    }}

    function keywordCloudClass() {{
      if (state.sentiment === "negative") {{
        return "cloud-negative";
      }}
      if (state.sentiment === "positive") {{
        return "cloud-positive";
      }}
      if (state.sentiment === "neutral") {{
        return "cloud-neutral";
      }}
      return "cloud-default";
    }}

    function wordFontSize(count, minCount, maxCount) {{
      if (maxCount === minCount) return 24;
      const normalized = (
        Math.sqrt(count) - Math.sqrt(minCount)
      ) / (
        Math.sqrt(maxCount) - Math.sqrt(minCount)
      );
      return Math.round(14 + normalized * 34);
    }}

    function estimateWordWidth(phrase, fontSize) {{
      return Math.max(fontSize * 2.4, phrase.length * fontSize * 0.58);
    }}

    function placeWord(index, textWidth, textHeight, placed, width, height) {{
      const centerX = width / 2;
      const centerY = height / 2;
      const angleSeed = index * 0.73;
      for (let step = 0; step < 2600; step += 1) {{
        const angle = angleSeed + step * 0.36;
        const radius = 2.8 * Math.sqrt(step);
        const x = centerX + Math.cos(angle) * radius;
        const y = centerY + Math.sin(angle) * radius;
        const box = {{
          left: x - textWidth / 2,
          right: x + textWidth / 2,
          top: y - textHeight / 2,
          bottom: y + textHeight / 2,
          x,
          y,
        }};
        if (
          box.left >= 10 &&
          box.right <= width - 10 &&
          box.top >= 10 &&
          box.bottom <= height - 10 &&
          !placed.some(existing => boxesCollide(box, existing))
        ) {{
          placed.push(box);
          return {{x, y}};
        }}
      }}
      return null;
    }}

    function boxesCollide(a, b) {{
      const padding = 5;
      return !(
        a.right + padding < b.left ||
        a.left - padding > b.right ||
        a.bottom + padding < b.top ||
        a.top - padding > b.bottom
      );
    }}

    function selectKeyword(phrase) {{
      const search = document.getElementById("review-search");
      state.keyword = state.keyword === phrase ? null : phrase;
      state.search = "";
      search.value = "";
      renderDashboard();
    }}

    function table(headers, rows) {{
      const head = headers.map(h => `<th>${{h}}</th>`).join("");
      const body = rows.map(row => {{
        const cells = row.map(cell => `<td>${{cell}}</td>`).join("");
        return `<tr>${{cells}}</tr>`;
      }}).join("");
      return `<table><thead><tr>${{head}}</tr></thead><tbody>${{body}}</tbody></table>`;
    }}

    function escapeHtml(value) {{
      return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }}

    function renderInsights(insights) {{
      document.getElementById("summary").textContent = insights.summary || "";
      document.getElementById("strengths").innerHTML = (insights.strengths || []).map(item => `
        <div class="insight">
          <h3>${{item.area}}</h3>
          <p>${{item.evidence}}</p>
          <p class="muted">${{item.impact}}</p>
        </div>`).join("") || `<p class="muted">No strengths detected.</p>`;
      document.getElementById("weaknesses").innerHTML = (insights.weaknesses || []).map(item => `
        <div class="insight">
          <h3>${{item.area}} <span class="priority">${{item.priority}}</span></h3>
          <p>${{item.evidence}}</p>
          <p><strong>Recommendation:</strong> ${{item.recommendation}}</p>
        </div>`).join("") || `<p class="muted">No weaknesses detected.</p>`;
    }}

    function renderReviews(reviews) {{
      document.getElementById("review-list").innerHTML = reviews.map(review => `
        <div class="review">
          <strong>${{review.title || "Untitled"}}</strong>
          <div class="muted">
            Rating ${{review.rating}} · ${{review.sentiment || "unlabeled"}}${{
              review.review_created_at ? " · " + review.review_created_at.slice(0, 10) : ""
            }}
          </div>
          <p>${{review.text}}</p>
        </div>`).join("") || `<p class="muted">No reviews match this filter.</p>`;
    }}

    function dateScope() {{
      if (!data.meta.date_from && !data.meta.date_to) return null;
      return `${{data.meta.date_from || "earliest"}} to ${{data.meta.date_to || "latest"}}`;
    }}

    function distributionPercentage(rows, label) {{
      const row = (rows || []).find(item => item.label === label);
      return row ? row.percentage : 0;
    }}

    function renderFilterSummary(filteredCount) {{
      const chips = [];
      if (state.rating) {{
        chips.push(
          `<button class="filter-chip" type="button" data-clear-filter="rating">` +
          `Rating ${{escapeHtml(state.rating)}} x</button>`
        );
      }}
      if (state.sentiment) {{
        chips.push(
          `<button class="filter-chip" type="button" data-clear-filter="sentiment">` +
          `${{escapeHtml(state.sentiment)}} x</button>`
        );
      }}
      if (state.keyword) {{
        chips.push(
          `<button class="filter-chip" type="button" data-clear-filter="keyword">` +
          `Keyword: ${{escapeHtml(state.keyword)}} x</button>`
        );
      }}
      if (state.search) {{
        chips.push(
          `<button class="filter-chip" type="button" data-clear-filter="search">` +
          `Search: ${{escapeHtml(state.search)}} x</button>`
        );
      }}
      document.getElementById("filter-summary").innerHTML = [
        `<span>${{filteredCount}} of ${{allReviews.length}} reviews</span>`,
        ...chips,
      ].join(" ");
      document.querySelectorAll("[data-clear-filter]").forEach(button => {{
        button.addEventListener("click", () => clearFilter(button.dataset.clearFilter || ""));
      }});
    }}

    function clearFilter(filterName) {{
      if (filterName === "rating") state.rating = null;
      if (filterName === "sentiment") state.sentiment = null;
      if (filterName === "keyword") state.keyword = null;
      if (filterName === "search") {{
        state.search = "";
        document.getElementById("review-search").value = "";
      }}
      renderDashboard();
    }}

    const subtitleParts = [
      `App ${{data.meta.app_id}}`,
      data.meta.country.toUpperCase(),
      `analysis ${{data.meta.analysis_run_id}}`
    ];
    const range = dateScope();
    if (range) subtitleParts.splice(2, 0, range);
    document.getElementById("subtitle").textContent = subtitleParts.join(" · ");
    document.getElementById("review-search").addEventListener("input", event => {{
      state.search = event.target.value.trim();
      renderDashboard();
    }});
    document.getElementById("clear-filters").addEventListener("click", () => {{
      state.rating = null;
      state.sentiment = null;
      state.keyword = null;
      state.search = "";
      document.getElementById("review-search").value = "";
      renderDashboard();
    }});

    renderDashboard();
  </script>
</body>
</html>
"""
