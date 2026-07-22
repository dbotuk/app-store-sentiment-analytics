# App Store Sentiment Analytics Specification

## Goal

Build a REST API that collects Apple App Store reviews for a specified app,
stores a reproducible review snapshot, runs sentiment and rating analytics, and
generates evidence-based product insights.

## Architecture Decision

The system separates review collection from review analysis internally, while
keeping the public API convenient for the main use cases.

This makes the pipeline more flexible:

- the same collected review snapshot can be re-analyzed later;
- analysis logic can evolve without fetching reviews again;
- collection failures and analysis failures can be tracked independently;
- future analytics stages can be added without changing the collection flow.

The public API must support both:

- one-shot collection and analysis from App Store input parameters;
- analysis over an already completed `ReviewCollectionRun`.

## Core Entities

### ReviewAnalysisJob

Public-facing job that coordinates a collection run and an analysis run.

Responsibilities:

- expose a simple API object for clients;
- support one-shot collect-and-analyze flow;
- support analysis over previously collected data;
- track overall status while preserving child run statuses.

Important fields:

```text
id
status: queued | collecting | analyzing | completed | failed
collection_run_id
analysis_run_id
source_type: new_collection | existing_collection
error_message
created_at
started_at
completed_at
```

### ReviewCollectionRun

Represents one attempt to fetch reviews from the App Store.

Responsibilities:

- store collection parameters;
- track collection status;
- store fetched and sampled reviews;
- record warnings, such as fewer reviews than requested;
- preserve a reproducible review snapshot for later analysis.

Important fields:

```text
id
status: queued | running | completed | failed
app_id
country
requested_limit
fetched_count
stored_count
sort
sampling
random_seed
date_from
date_to
error_message
warnings_json
created_at
started_at
completed_at
```

### AnalysisRun

Represents one analysis over an existing collection run.

Responsibilities:

- run text preprocessing;
- run sentiment analysis;
- calculate rating metrics;
- calculate sentiment metrics;
- compare rating and sentiment signals;
- prepare keyword evidence;
- optionally generate OpenAI insights and dashboard artifacts.

Important fields:

```text
id
collection_run_id
status: queued | running | completed | failed
sentiment_model
insight_provider
insight_model
error_message
metrics_json
sentiment_rating_alignment_json
keywords_json
insights_json
dashboard_path
created_at
started_at
completed_at
```

`sentiment_model` is fixed internally and stored for traceability.
`insight_provider` is derived from `analysis.generate_insights`: `openai` when
insights are enabled, `disabled` when they are skipped. Provider names are not
exposed as create-request options.

### Review

Represents one normalized App Store review collected during a collection run.

Important fields:

```text
id
collection_run_id
external_review_id
app_id
country
title
text
rating
author
app_version
review_created_at
raw_json
clean_text
sentiment_label
sentiment_score
sentiment_rating_conflict
```

## API Shape

The public API has one high-level analysis job endpoint and separate collection
endpoints for users who want to pre-collect data and analyze it later.

### Collection

```http
POST /api/v1/collections
GET /api/v1/collections/{collection_run_id}
GET /api/v1/collections/{collection_run_id}/reviews
GET /api/v1/collections/{collection_run_id}/reviews.csv
```

Use this when the user wants to collect and persist a review snapshot without
running analysis immediately.

Collection request:

```json
{
  "app_id": "570060128",
  "country": "us",
  "limit": 100,
  "sort": "mostRecent",
  "sampling": "RANDOM",
  "random_seed": 42,
  "date_from": "2026-01-01",
  "date_to": "2026-01-31"
}
```

Sorting and sampling semantics:

- `sort=mostRecent` requests reviews from Apple in most-recent-first order.
- `sort=mostHelpful` requests reviews from Apple in helpfulness-ranked order.
- `sampling=LATEST` does not perform an additional date sort; it takes the first
  `limit` reviews from the fetched order.
- Therefore, `sort=mostRecent` plus `sampling=LATEST` means latest reviews by date,
  while `sort=mostHelpful` plus `sampling=LATEST` means the first reviews from
  Apple's helpfulness-ranked result.
- `sampling=RANDOM` samples randomly from the fetched review pool.
- `sampling=BALANCED` samples across rating groups.
- Date-bounded collection should prefer `sort=mostRecent`, because the collector can
  stop fetching pages once reviews become older than `date_from`.
- Apple's public review feed does not expose server-side date range parameters.
  `date_from` and `date_to` are applied while retrieving and filtering fetched
  pages.
- The fetched pool is limited by `APP_STORE_MAX_PAGES`, which defaults to `10`.

### Review Analysis Jobs

```http
POST /api/v1/review-analyses
GET /api/v1/review-analyses/{analysis_job_id}
GET /api/v1/review-analyses/{analysis_job_id}/reviews
GET /api/v1/review-analyses/{analysis_job_id}/reviews.csv
GET /api/v1/review-analyses/{analysis_job_id}/metrics
GET /api/v1/review-analyses/{analysis_job_id}/sentiment-rating
GET /api/v1/review-analyses/{analysis_job_id}/keywords
GET /api/v1/review-analyses/{analysis_job_id}/insights
GET /api/v1/review-analyses/{analysis_job_id}/dashboard.html
```

One-shot request:

```json
{
  "source": {
    "type": "new_collection",
    "collection": {
      "app_id": "570060128",
      "country": "us",
      "limit": 100,
      "sort": "mostRecent",
      "sampling": "RANDOM",
      "random_seed": 42,
      "date_from": "2026-01-01",
      "date_to": "2026-01-31"
    }
  },
  "analysis": {
    "generate_insights": true,
    "generate_dashboard": true
  }
}
```

Analyze an existing collection:

```json
{
  "source": {
    "type": "existing_collection",
    "collection_run_id": "uuid"
  },
  "analysis": {
    "generate_insights": true,
    "generate_dashboard": true
  }
}
```

Validation rules:

- `source.type=new_collection` requires `source.collection`;
- `source.type=existing_collection` requires `source.collection_run_id`;
- exactly one source mode is allowed;
- existing collection must have `status=completed`;
- `date_from` must be earlier than or equal to `date_to`;
- `analysis.generate_insights=false` disables the OpenAI insight call;
- `analysis.generate_dashboard=false` skips dashboard artifact generation;
- `analysis.insight_model` can only be set when `generate_insights=true`;
- analysis must fail fast if the collection has zero stored reviews.

## Flow

### One-shot collect and analyze

```mermaid
flowchart TD
    A["Client POST /review-analyses with new_collection source"] --> B["Create ReviewAnalysisJob"]
    B --> C["Create ReviewCollectionRun"]
    C --> D["Fetch date-scoped reviews from App Store collector"]
    D --> E["Normalize review fields"]
    E --> F["Apply sampling strategy"]
    F --> G["Store Review snapshot"]
    G --> H["Mark collection completed"]
    H --> I["Create AnalysisRun"]
    I --> J["Run analysis pipeline"]
    J --> K["Mark analysis job completed"]
```

### Analyze previously collected data

```mermaid
flowchart TD
    A["Client POST /collections"] --> B["Create ReviewCollectionRun"]
    B --> C["Fetch date-scoped reviews, sample, and store Review snapshot"]
    C --> D["Mark collection completed"]
    D --> E["Client POST /review-analyses with existing_collection source"]
    E --> F["Validate completed collection"]
    F --> G["Create ReviewAnalysisJob"]
    G --> H["Create AnalysisRun"]
    H --> I["Run analysis pipeline"]
    I --> J["Mark analysis job completed"]
```

### Dashboard Interaction

The dashboard is a standalone HTML artifact. It supports client-side
cross-filtering over the collected review snapshot:

- selecting a rating bucket recalculates KPIs, rating distribution, sentiment
  distribution, alignment, keywords, word cloud, and review list for that rating;
- selecting a sentiment segment applies the same recalculation for that
  sentiment;
- selecting a keyword from the keyword table filters the full dashboard to reviews
  that contain that keyword;
- selecting a word-cloud keyword filters the full dashboard to reviews that
  contain that keyword;
- selecting the same active filter again clears that filter;
- clearing all filters restores the full collected snapshot;
- insights stay static and represent the full analysis run, not the current
  filtered scope.

### Analysis pipeline

```mermaid
flowchart TD
    A["Load stored reviews from collection"] --> B["Clean review text"]
    B --> C["Run sentiment analysis"]
    C --> D["Calculate rating metrics"]
    C --> E["Calculate sentiment metrics"]
    D --> F["Compare rating vs sentiment"]
    E --> F
    C --> G["Extract positive and negative keywords"]
    F --> H["Build aligned exclusive keyword evidence"]
    G --> H
    H --> I{"generate_insights?"}
    I -->|true| J["Generate OpenAI GPT insights"]
    I -->|false| K["Record insights disabled"]
    J --> L{"generate_dashboard?"}
    K --> L
    L -->|true| M["Generate dashboard artifact"]
    L -->|false| N["Skip dashboard artifact"]
    M --> O["Persist analysis results"]
    N --> O
```

## Required Analytics

### Rating Metrics

- total reviews;
- average rating;
- rating distribution by count and percentage.

### Sentiment Metrics

- positive, neutral, negative counts;
- sentiment percentages;
- sentiment confidence summary.

### Sentiment vs Rating Comparison

This is a required analytics section.

Purpose:

- detect where textual sentiment agrees with numeric rating;
- quantify rating/sentiment disagreement without exposing raw conflict examples;
- improve trust in the sentiment model;
- expose potentially interesting product signals, such as high-rating reviews
  with negative complaints.

Required outputs:

```json
{
  "alignment": {
    "aligned_count": 84,
    "conflict_count": 16,
    "alignment_rate": 84.0
  },
  "matrix": {
    "1": { "positive": 0, "neutral": 1, "negative": 12 },
    "2": { "positive": 1, "neutral": 2, "negative": 8 },
    "3": { "positive": 3, "neutral": 7, "negative": 2 },
    "4": { "positive": 12, "neutral": 4, "negative": 1 },
    "5": { "positive": 42, "neutral": 4, "negative": 1 }
  },
  "per_sentiment_alignment": {
    "positive": {
      "aligned_count": 54,
      "conflict_count": 4,
      "total_count": 58,
      "alignment_rate": 93.1
    },
    "neutral": {
      "aligned_count": 7,
      "conflict_count": 7,
      "total_count": 14,
      "alignment_rate": 50.0
    },
    "negative": {
      "aligned_count": 23,
      "conflict_count": 5,
      "total_count": 28,
      "alignment_rate": 82.14
    }
  }
}
```

Alignment rules:

```text
rating 1-2 + negative sentiment -> aligned
rating 3 + neutral sentiment -> aligned
rating 4-5 + positive sentiment -> aligned
everything else -> potential conflict
```

Sentiment labels are not rating-adjusted. Ratings are used only to calculate
sentiment-rating alignment and identify conflicts.

Default implementation:

- API model id: `transformer_sentiment`;
- default Hugging Face model:
  `cardiffnlp/twitter-roberta-base-sentiment-latest`;
- the default model is loaded during API startup;
- model output is normalized to `positive`, `neutral`, or `negative`;
- `SENTIMENT_TRANSFORMER_MODEL` can point to another Hugging Face model id or a
  local model path.
- `SENTIMENT_TRANSFORMER_MAX_LENGTH` defaults to `512` to safely truncate long
  App Store reviews for BERT-family models.

## Keyword Analysis

Keyword extraction is required.

Run separately for:

- positive reviews, to identify strengths;
- negative reviews, to identify weaknesses.

Inputs:

```text
positive source = sentiment positive
negative source = sentiment negative
```

## Insights

Insights are generated as the final interpretation layer over:

- rating metrics;
- sentiment metrics;
- sentiment-vs-rating comparison;
- positive keywords;
- negative keywords;
- representative reviews.

Each insight must include evidence.

Deterministic insight evidence is selected with an app-agnostic strategy:

- use only aligned reviews for keyword evidence:
  - positive evidence = positive sentiment + 4/5-star rating;
  - negative evidence = negative sentiment + 1/2-star rating;
- choose up to top 3 negative keywords/phrases that appear in aligned negative
  reviews and do not appear in aligned positive reviews;
- choose up to top 3 positive keywords/phrases that appear in aligned positive
  reviews and do not appear in aligned negative reviews;
- for each selected sentiment/keyword pair, sample up to 5 matching aligned
  reviews;
- do not duplicate the same review across representative review samples.

When `generate_insights=true`, insight generation uses OpenAI. The analysis step
sends computed evidence directly to an OpenAI GPT model and lets the model
synthesize the final summary, strengths, weaknesses, and recommendations using
only that evidence.

When `generate_insights=false`, the OpenAI call is skipped. Metrics, sentiment
alignment, keywords, reviews, CSV export, and dashboard generation still run; the
insights payload records that insight generation was disabled.

For OpenAI insights, `summary` must be one standalone paragraph with the overall
product-level conclusion before the detailed strengths and weaknesses.

`weaknesses[].priority` is generated by the OpenAI model from the provided
evidence and constrained by the response schema to `high`, `medium`, or `low`.
The backend does not currently calculate deterministic priority scores.

Default OpenAI insight model: `gpt-5.6-sol`.

If `OPENAI_API_KEY` is missing or the OpenAI call fails while
`generate_insights=true`, the analysis run fails.

## Expansion Points

### Storage

- Replace SQLite with PostgreSQL for concurrent access, larger datasets, backups,
  and production operations.
- Add schema migrations.

### Job Execution

- Move from in-process background tasks to a dedicated worker layer.
- Persist job state across API restarts.
- Add retries, timeouts, cancellation, and step-level restart support.

### Parallel Analysis

- Batch and parallelize sentiment inference.
- Run metrics, keyword extraction, and insight evidence preparation as independent
  analysis steps where possible.
- Aggregate partial results before OpenAI insight generation and dashboard
  rendering.

### Conflict Review Analysis

- Add a dedicated analysis block for reviews where rating and sentiment do not
  align.
- Calculate separate keywords, examples, and insights for conflict reviews.
- Use this to expose cases such as high-rating reviews with negative text or
  low-rating reviews with positive text.

### Configurable Insight Evidence

- Add request parameters such as `keyword_top_k`, `keyword_top_p`,
  `min_keyword_score`, `include_conflicting_reviews`, and `reviews_per_keyword`.
- Let users control which signals are included in the OpenAI evidence payload.
- Optionally replace LLM-generated weakness priority with a hybrid deterministic
  severity score plus LLM explanation.

### Service Boundaries

- Keep collection, analysis, insight generation, dashboard generation, and export
  as separate internal modules.
- Extract them into separate services if workload or deployment requirements grow.

### Artifact Storage

- Move generated dashboards and CSV exports from local filesystem storage to S3,
  GCS, or another object storage backend.
- Keep a storage abstraction so local and production environments can use
  different implementations.

### Model Gateway

- Access sentiment inference through a model gateway interface.
- Allow the local Hugging Face pipeline to be replaced with a hosted inference
  endpoint without changing the API workflow.

### Versioning and Reproducibility

- Store pipeline version, sentiment model version, insight model version, prompt
  version, keyword extraction parameters, sampling parameters, and dashboard
  schema version for every `AnalysisRun`.

### Security and Observability

- Add authentication, authorization, rate limiting, and request quotas.
- Add structured logs, duration metrics, external API latency, OpenAI failure
  metrics, model inference timing, dashboard generation timing, readiness probes,
  and liveness probes.

### Deployment and CI/CD

- Add separate local, staging, and production profiles.
- Use managed database infrastructure, secret management, persistent artifact
  storage, autoscaling workers, readiness checks, and liveness checks.
- Add CI/CD steps for linting, formatting checks, type checks, tests, Docker build
  validation, OpenAPI schema validation, and deployment smoke tests.
