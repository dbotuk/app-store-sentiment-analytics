# App Store Review Analysis API - Work Report

## 1. Project Overview

This project implements a REST API for Apple App Store review analysis. The
system collects reviews for a specified App Store application, stores them as a
reproducible collection snapshot, runs a separate analysis workflow, calculates
review metrics, performs transformer-based sentiment analysis, extracts
keywords, generates GPT-based product insights, and creates an interactive HTML
dashboard.

The solution was designed as a small end-to-end analytical system rather than a
single script. The main architectural idea is to separate data collection from
data analysis. This allows the same collected review snapshot to be analyzed
multiple times without calling the external Apple review feed again.

## 2. High-Level Architecture

```mermaid
flowchart TD
    A["Client / Postman"] --> B["FastAPI REST API"]
    B --> C["ReviewAnalysisJob"]

    C --> D{"Source type"}
    D -->|new_collection| E["ReviewCollectionRun"]
    D -->|existing_collection| F["Existing collection snapshot"]

    E --> G["Apple public customer reviews feed"]
    G --> H["Date filtering, de-duplication, sampling"]
    H --> I["SQLite reviews snapshot"]
    F --> I

    I --> J["AnalysisRun"]
    J --> K["Text cleaning"]
    K --> L["Transformer sentiment model"]
    L --> M["Metrics"]
    M --> N["Rating vs sentiment alignment"]
    N --> O["Keyword extraction"]
    O --> P["Structured evidence payload"]
    P --> Q["OpenAI GPT insights"]
    Q --> R["Dashboard, CSV, API result endpoints"]
```

The core entities are:

- `ReviewCollectionRun`: represents one review retrieval run.
- `AnalysisRun`: represents one analysis run over an existing review snapshot.
- `ReviewAnalysisJob`: orchestrates collection and analysis into one
  user-facing workflow.

`ReviewCollectionRun` is responsible only for retrieval and persistence of raw
review data. `AnalysisRun` is responsible for NLP processing, metrics,
sentiment-rating comparison, keywords, insights, and dashboard generation.
`ReviewAnalysisJob` coordinates these two steps and exposes a simpler API flow
to the client.

This separation improves reproducibility. If the NLP logic, insight prompt, or
dashboard rendering changes, the same stored collection can be re-analyzed
without changing the underlying dataset.

## 3. Main Architecture Decisions

### FastAPI

FastAPI was selected because it provides a clean REST API structure, typed
request and response schemas, Pydantic validation, background task support, and
automatic Swagger documentation. This is useful for a test task because the API
can be demonstrated directly through `/docs` or Postman.

### SQLite

SQLite is used as local persistent storage. It is enough for this local
demo-oriented project because it requires no external infrastructure while still
allowing the system to persist collection runs, analysis runs, reviews, metrics,
insights, and generated artifact paths.

The database stores the result of each run, so the API does not lose results
after the request is finished.

### Background Jobs

Collection, transformer inference, OpenAI insights, and dashboard generation can
take time. For that reason, the API returns `202 Accepted` and a job id instead
of blocking the HTTP request until the entire workflow is finished.

The client can poll the job status endpoint until the job is completed or
failed.

### HTML Dashboard Artifact

The dashboard is generated as a standalone HTML file. This avoids the need for a
separate dashboard server. The API generates the artifact and serves it through
an endpoint.

### OpenAI as Synthesis Layer

OpenAI is used only for final insight synthesis. The backend computes metrics,
alignment, keywords, and representative review evidence first. The GPT model
receives structured evidence and converts it into product-level conclusions,
strengths, weaknesses, and recommendations.

This keeps deterministic calculations inside the backend and uses the LLM only
where natural language synthesis is valuable.

## 4. API Workflows

The API supports two main workflows.

### 4.1 One-Shot Collection and Analysis

The main endpoint starts the full workflow: collect reviews and then analyze
them.

```text
POST /api/v1/review-analyses
```

Example request:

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
      "random_seed": 42
    }
  },
  "analysis": {
    "generate_insights": true,
    "generate_dashboard": true
  }
}
```

In this workflow, the system creates a `ReviewCollectionRun`, fetches reviews,
stores the selected reviews, creates an `AnalysisRun`, runs the analytical
pipeline, and exposes results through API endpoints.

### 4.2 Analysis of Existing Collection

The API also supports re-analysis of a previously collected review snapshot.

```text
POST /api/v1/review-analyses
```

Example request:

```json
{
  "source": {
    "type": "existing_collection",
    "collection_run_id": "COLLECTION_RUN_ID"
  },
  "analysis": {
    "generate_insights": true,
    "generate_dashboard": true
  }
}
```

This workflow is useful when the data has already been collected and only the
analysis logic needs to be rerun.

## 5. Job Lifecycle

After a review analysis job is created, the API returns an `analysis_job_id`.
The client can check progress through:

```text
GET /api/v1/review-analyses/{analysis_job_id}
```

Supported job statuses:

- `queued`
- `collecting`
- `analyzing`
- `completed`
- `failed`

If a runtime failure happens during collection or analysis, the job is marked as
`failed` and the error message is stored in the job response. Invalid request
payloads are rejected through schema validation before a job is created.

## 6. Data Collection Logic

The collector uses the public Apple customer reviews feed. It receives:

- `app_id`
- `country`
- `limit`
- `sort`
- `sampling`
- optional `random_seed`
- optional `date_from`
- optional `date_to`

The collector fetches Apple review pages, parses review entries, removes
duplicates, applies optional date filters, and returns a fetched review pool.
The final stored reviews are selected from that fetched pool according to the
requested sampling strategy.

Important collection details:

- `country` controls the App Store storefront, for example `us`.
- `sort=mostRecent` requests reviews ordered by recency.
- `sort=mostHelpful` requests Apple's helpfulness ordering.
- `date_from` and `date_to` are inclusive.
- Date filtering is applied during retrieval after receiving Apple pages because
  the public Apple feed does not provide server-side date range parameters.
- The current maximum number of fetched Apple pages is controlled by
  `APP_STORE_MAX_PAGES`, which defaults to `10`.

For a `RANDOM` request with `limit=100`, the system does not simply take the
first 100 reviews. It first builds a fetched pool from available pages and then
randomly selects 100 reviews from that pool.

The actual amount of retrieved and stored data is visible through:

- `fetched_count`
- `stored_count`

## 7. Sampling Logic

The API supports three sampling strategies: `LATEST`, `RANDOM`, and `BALANCED`.

### LATEST

`LATEST` takes the first `limit` reviews from the fetched order. When used with
`sort=mostRecent`, this means the latest reviews by date. When used with
`sort=mostHelpful`, it takes the first reviews from Apple's helpfulness ordering.

### RANDOM

`RANDOM` selects reviews randomly from the fetched pool. The request can include
`random_seed`, which makes the selection reproducible for demos and tests.

### BALANCED

`BALANCED` groups reviews by rating and samples across rating buckets. This
reduces the chance of getting a heavily one-sided dataset, for example a sample
made almost entirely of 5-star reviews.

## 8. Data Processing

The analysis step extracts and persists key review fields:

- review title
- review text
- rating
- author
- app version
- review creation date
- external review id
- raw Apple JSON payload

The original review text is preserved for export and traceability. A cleaned
version of the text is also generated and used for NLP processing.

Storing the raw Apple JSON response is useful for debugging and future parser
changes because it keeps the original external payload available.

## 9. Sentiment Analysis

Sentiment analysis uses a BERT-like transformer model through the Hugging Face
pipeline:

```text
cardiffnlp/twitter-roberta-base-sentiment-latest
```

The model is loaded during API server startup. This makes startup slower, but it
avoids paying the model loading cost during the first analysis request. It also
makes missing dependencies or model loading problems visible immediately when
the server starts.

The system does not use rating to adjust the sentiment result. The sentiment
label is the model output. For example, if a review has 5 stars but the text is
negative, the final sentiment remains negative and the review is marked as a
rating-sentiment conflict.

## 10. Metrics

The metrics endpoint is:

```text
GET /api/v1/review-analyses/{analysis_job_id}/metrics
```

The calculated metrics are:

- `total_reviews`
- `average_rating`
- `rating_distribution`
- `sentiment_distribution`
- `sentiment_confidence`

`average_rating` gives a high-level numerical satisfaction score.
`rating_distribution` shows how reviews are distributed across 1-star to 5-star
ratings. `sentiment_distribution` shows the tone of review text independently of
the numeric rating. `sentiment_confidence` summarizes model confidence values.

These metrics cover the basic statistical requirements and also provide input
for insights and dashboard visualizations.

## 11. Rating vs Sentiment Alignment

The sentiment-rating comparison endpoint is:

```text
GET /api/v1/review-analyses/{analysis_job_id}/sentiment-rating
```

The alignment rule is:

- rating `1-2` should align with negative sentiment
- rating `3` should align with neutral sentiment
- rating `4-5` should align with positive sentiment

The output includes:

- aligned review count
- conflict count
- overall alignment rate
- matrix by rating and sentiment
- alignment rate per sentiment

This comparison is useful because numerical ratings and review text can
disagree. The alignment metric exposes these cases instead of hiding them.

## 12. Keyword Extraction

The keywords endpoint is:

```text
GET /api/v1/review-analyses/{analysis_job_id}/keywords
```

Keywords are extracted separately for positive and negative reviews. This is
important because keyword frequency without sentiment context is less useful for
product analysis.

The keyword output contains:

- `phrase`
- `count`
- `score`

`count` represents how often the phrase appears in the selected review group.
`score` is used for ranking terms so that more relevant phrases appear first.

For GPT insight evidence, the system uses a stricter keyword selection strategy:

1. Select aligned positive and aligned negative reviews.
2. Extract candidate keywords separately for each group.
3. Keep top negative keywords that do not appear in aligned positive reviews.
4. Keep top positive keywords that do not appear in aligned negative reviews.
5. For each selected keyword, attach representative reviews.

This reduces generic terms and keeps more characteristic positive and negative
signals.

Representative reviews are sampled per keyword and deduplicated so that the
same review is not reused across keyword groups when possible.

## 13. Insight Generation

The insights endpoint is:

```text
GET /api/v1/review-analyses/{analysis_job_id}/insights
```

Insights are generated with an OpenAI GPT model from a structured evidence
payload. The model does not receive only raw reviews. Before the OpenAI request,
the backend prepares analytical evidence.

The GPT input includes:

- metrics
- rating distribution
- sentiment distribution
- sentiment-rating alignment summary
- rating/sentiment matrix
- per-sentiment alignment rates
- top positive and negative keywords
- aligned exclusive keywords
- representative reviews grouped by keyword

The prompt instructs the model to use only the provided evidence and not invent
counts, percentages, features, issues, or review quotes.

The GPT output includes:

- one general summary paragraph
- up to 3 strengths
- up to 3 weaknesses
- evidence for each item
- impact or recommendation
- related keywords
- representative review snippets
- metadata with provider and model

The system does not rely on predefined product areas. Strengths and weaknesses
are generated from the provided evidence, which makes the approach more flexible
for different applications.

If `generate_insights=true`, OpenAI insight generation is part of the analysis
workflow. If the OpenAI call fails, the analysis run is marked as failed. If a
fast or offline run is needed, the request can explicitly set:

```json
{
  "generate_insights": false,
  "generate_dashboard": true
}
```

## 14. Raw Review Data Export

The API provides raw review data as JSON and CSV:

```text
GET /api/v1/review-analyses/{analysis_job_id}/reviews
GET /api/v1/review-analyses/{analysis_job_id}/reviews.csv
```

The CSV export includes fields such as:

- title
- text
- rating
- clean text
- sentiment label
- sentiment score
- sentiment-rating conflict flag

This makes the analysis auditable because the user can inspect the exact reviews
used for the generated metrics and insights.

## 15. Dashboard

The dashboard endpoint is:

```text
GET /api/v1/review-analyses/{analysis_job_id}/dashboard.html
```

The dashboard is a standalone interactive HTML artifact. It includes:

- static insights section
- current filter scope
- KPI cards
- rating distribution
- sentiment pie chart
- alignment metrics
- keyword table
- word cloud
- review list

The dashboard is generated after the analysis run and can also be downloaded or
opened as a local HTML file.

## 16. Dashboard Filtering

Dashboard filtering works entirely in the browser. When no filter is selected,
the dashboard shows general data for the whole analysis run.

Supported interactions:

- select a rating
- select a sentiment from the pie chart
- select a keyword from the keyword table
- select a word from the word cloud
- filter reviews by text search
- clear active filters

When a rating, sentiment, keyword, or search filter is selected, the dynamic
dashboard blocks are recalculated for the filtered reviews.

Filtered blocks:

- KPI values
- rating distribution
- sentiment pie chart
- alignment value
- keyword table
- word cloud
- review list

The GPT insights section is not filtered. It remains a static full-run summary
because it represents the overall conclusion for the complete dataset, not a
temporary UI slice.

Clicking an already selected filter deselects it and returns the dashboard to
the general state.

## 17. Error Handling and Validation

The API validates request parameters using Pydantic schemas.

Examples of validation rules:

- `limit` must be between `1` and `100`
- `country` must be a two-character code
- `date_from` must be earlier than or equal to `date_to`
- unsupported sampling strategies are rejected
- unsupported request body fields are rejected

Runtime failures are stored in job state. If collection or analysis fails, the
corresponding run is marked as `failed` and includes an `error_message`.

This makes errors visible through status endpoints instead of failing silently.

## 18. Requirement Coverage

The implemented solution covers the core task requirements:

- Collect 100 reviews for a specified App Store app.
- Support configurable app id.
- Support country selection.
- Support `LATEST`, `RANDOM`, and `BALANCED` sampling strategies.
- Support optional date bounds during retrieval.
- Handle invalid input and runtime failures.
- Extract title, text, rating, author, version, and review date.
- Clean review text for NLP processing.
- Calculate average rating.
- Calculate rating distribution.
- Perform transformer-based sentiment analysis.
- Calculate sentiment distribution.
- Compare rating and sentiment through alignment metrics.
- Identify common positive and negative keywords.
- Generate actionable GPT-based insights.
- Expose REST API endpoints for collection, analysis, metrics, insights, raw
  reviews, CSV export, and dashboard artifact.
- Include README setup instructions.
- Include a sample report and dashboard.
- Provide Docker-based local run instructions.

Cloud deployment was not included because cloud access was not provided and the
deployment requirement was listed as a bonus item. The project is containerized,
so the same application can be deployed to a container-based environment later.

## 19. Production and Architecture Expansion Points

### Storage

SQLite can be replaced with PostgreSQL, and schema migrations can be added. This
would provide better support for concurrent access, larger datasets, backups,
and production operations.

### Job Execution

In-process background tasks can be replaced with a dedicated worker layer. Job
state should remain persistent, and the system should support retries, timeouts,
cancellation, and restart after server failure.

### Parallel Analysis

The analysis pipeline can be parallelized. Sentiment inference can run in
batches, while metrics, keyword extraction, and evidence preparation can be
computed independently and then aggregated before insight generation.

### Conflict Review Analysis

The system can add a separate analysis block for reviews where rating and
sentiment are not aligned. These reviews can be valuable because they expose
cases such as high ratings with negative text or low ratings with positive text.
For those reviews, the system can calculate separate keywords, representative
examples, and insights.

### Configurable Insight Evidence

Insight generation can be made more configurable. Future request parameters can
include:

- `keyword_top_k`
- `keyword_top_p`
- `min_keyword_score`
- `include_conflicting_reviews`
- `reviews_per_keyword`

This would let users control which signals are included in the GPT evidence
payload.

### Service Boundaries

The current application is a single FastAPI service, but the internal boundaries
are already clear: collection, analysis, insight generation, dashboard
generation, and export. These areas can be extracted into separate modules or
services if the system grows.

### Artifact Storage

Generated dashboards and CSV files can be moved from local filesystem storage to
object storage such as S3 or GCS. This would make artifacts durable and easier
to serve in production.

### Model Gateway

The sentiment model can be accessed through a model gateway interface. This
would allow the local Hugging Face pipeline to be replaced with a hosted
inference endpoint without changing the API workflow.

### Versioning and Reproducibility

Each `AnalysisRun` can store:

- pipeline version
- sentiment model version
- insight model version
- prompt version
- keyword extraction parameters
- dashboard schema version

This would make old results easier to explain and reproduce.

### Security

Production usage should include authentication, authorization, rate limiting,
and request quotas. This is important because review collection and GPT insight
generation can be relatively expensive operations.

### Observability

The system can be extended with structured logs, metrics, traces, and error
monitoring. Useful measurements include:

- collection duration
- external Apple feed latency
- sentiment inference duration
- OpenAI request duration and failures
- dashboard generation duration
- job success and failure rates

### Deployment

A production deployment setup can include separate local, staging, and
production profiles. Production should use managed database infrastructure,
secret management, persistent artifact storage, autoscaling workers, readiness
checks, and liveness checks.

### CI/CD

The CI/CD pipeline can run linting, formatting checks, type checks, tests,
Docker build validation, OpenAPI schema validation, and a smoke test after
deployment.

## 20. Conclusion

The final solution provides a complete analytical workflow for App Store review
analysis. Reviews are collected as reproducible snapshots, analysis is stored as
a separate run, metrics and NLP outputs are available through API endpoints, raw
data can be exported as CSV, GPT insights are built from structured evidence,
and the interactive dashboard allows the user to explore the results without a
separate frontend service.
