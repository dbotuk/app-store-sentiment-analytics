# App Store Sentiment Analytics

REST API for collecting Apple App Store reviews, calculating review metrics,
comparing rating and sentiment signals, extracting keywords, and
generating evidence-based product insights with an interactive HTML dashboard.

## Features

- Collect App Store reviews from the public customer reviews feed.
- Support `LATEST`, `RANDOM`, and `BALANCED` sampling.
- Optionally filter fetched reviews by inclusive `date_from` / `date_to` bounds.
- Persist reusable review snapshots as `ReviewCollectionRun`.
- Run one-shot collect-and-analyze jobs or analyze previously collected data.
- Calculate average rating, rating distribution, sentiment distribution, and
  sentiment-vs-rating alignment.
- Extract positive and negative keywords/keyphrases.
- Optionally generate evidence-based strengths, weaknesses, priorities, and
  recommendations.
- Export raw review data as CSV.
- Generate standalone interactive dashboard HTML artifacts with cross-filtering
  across ratings, sentiment, keywords, and reviews. Insights remain a static
  full-run summary.

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.

Alternatively:

```bash
make install
make run
```

Run checks:

```bash
make check
```

## Docker

```bash
cp .env.example .env
# edit .env and set OPENAI_API_KEY
docker compose up --build
```

The Docker setup stores SQLite data in `./data` and generated artifacts in
`./artifacts`. Environment variables are loaded from `.env`, while the compose
file overrides `DATABASE_URL` and `ARTIFACTS_DIR` for container paths.

The Docker image pre-installs a CPU-only PyTorch wheel before installing the
project dependencies. This avoids downloading large CUDA/NVIDIA packages that
are not needed for the local sentiment-analysis demo.

If Docker returns `Cannot connect to the Docker daemon` or a `500 Internal Server
Error`, restart Docker Desktop first. If the previous failed build left a broken
cache, rebuild with:

```bash
docker compose down --remove-orphans
docker builder prune -f
docker compose build --no-cache api
docker compose up
```

## API Examples

Create a collection run:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/collections \
  -H "Content-Type: application/json" \
  -d '{"app_id":"570060128","country":"us","limit":100}'
```

Sorting and sampling semantics:

- `sort=mostRecent` asks Apple for reviews ordered by most recent first.
- `sort=mostHelpful` asks Apple for reviews ordered by Apple's helpfulness ranking.
- `sampling=LATEST` takes the first `limit` reviews from the fetched order. Therefore,
  it means latest by date only when used with `sort=mostRecent`.
- `sampling=RANDOM` randomly samples from fetched reviews.
- `sampling=BALANCED` samples across rating groups to avoid a one-sided rating mix.
- For date ranges, prefer `sort=mostRecent`; it allows the collector to stop fetching
  once reviews become older than `date_from`.

Create a one-shot review analysis job:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/review-analyses \
  -H "Content-Type: application/json" \
  -d '{
    "source": {
      "type": "new_collection",
      "collection": {
        "app_id": "570060128",
        "country": "us",
        "limit": 100,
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
  }'
```

Analyze an existing collection:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/review-analyses \
  -H "Content-Type: application/json" \
  -d '{
    "source": {
      "type": "existing_collection",
      "collection_run_id": "COLLECTION_RUN_ID"
    },
    "analysis": {
      "generate_insights": true,
      "generate_dashboard": true
    }
  }'
```

Insights use the OpenAI Responses API by default to synthesize the final insight
JSON from computed metrics, sentiment-rating alignment, keywords, and
representative reviews. Set `OPENAI_API_KEY` first. Without a key, or if the
OpenAI request fails, the analysis run is marked as failed when
`generate_insights=true`.

For a quick local demo without OpenAI, disable insight generation:

```json
"analysis": {
  "generate_insights": false,
  "generate_dashboard": true
}
```

Fetch results:

```bash
curl http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}
curl http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}/metrics
curl http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}/sentiment-rating
curl http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}/keywords
curl http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}/insights
```

Download artifacts:

```bash
curl -OJ http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}/reviews.csv
curl -OJ http://127.0.0.1:8000/api/v1/review-analyses/{analysis_job_id}/dashboard.html
```

## Sample Report

A generated demo report is included:

- [reports/sample_report.md](reports/sample_report.md)
- [reports/sample_dashboard.html](reports/sample_dashboard.html)

Regenerate it after setting `OPENAI_API_KEY`:

```bash
python scripts/generate_sample_report.py --app-id 570060128 --country us --limit 100
```

## Architecture

```text
FastAPI API
  -> ReviewAnalysisJob
      -> ReviewCollectionRun
          -> App Store collector
          -> Review snapshot in SQLite
      -> AnalysisRun
          -> text cleaning
          -> sentiment analysis
          -> metrics
          -> sentiment-vs-rating comparison
          -> keywords
          -> insights
          -> dashboard artifact
```

The public API is simple, but internally collection and analysis are separated.
This allows re-analysis of the same collected snapshot without fetching reviews
again.

## Design Decisions

- **FastAPI + SQLite**: enough for a local test task, easy to run and inspect.
- **No Airflow**: the workload is API-driven, not a scheduled batch DAG.
- **No Kafka**: there is no real-time event stream or multiple independent consumers.
- **In-process background jobs**: pragmatic for local demo; Celery/RQ + Redis would be
  the production extension.
- **Transformer sentiment**: uses a Hugging Face BERT-family classifier
  (`cardiffnlp/twitter-roberta-base-sentiment-latest` by default). Ratings are not
  used to adjust sentiment labels; they are only compared against sentiment to
  expose conflicts through the alignment metric. The model is loaded during API
  startup, so the first analysis job does not pay the model-load cost.
- **Grounded GPT insights**: computed metric, alignment, keyword, and representative
  review evidence is sent to OpenAI GPT for final summaries and recommendations.
- **Dashboard as HTML artifact**: no separate Streamlit/Dash server is required.

## Expansion Points

- **Topic modeling**: can be added later as a separate analysis extension, run
  independently for positive and negative reviews, and exposed through a dedicated
  `/topics` endpoint once the output contract is stable.
- **Worker queue**: move in-process background tasks to Celery/RQ + Redis for
  production-scale execution.

## Limitations

- Public App Store review feeds expose a limited fetched pool. `RANDOM`
  means random sampling from fetched reviews, not guaranteed random sampling across
  every historical App Store review.
- Apple's public review RSS feed does not provide server-side date range
  parameters. The collector applies date bounds while retrieving pages and can
  stop early for `mostRecent` requests once reviews are older than `date_from`.
- The default sentiment classifier downloads model weights during API startup.
  For offline demos, pre-warm the Hugging Face cache or configure
  `SENTIMENT_TRANSFORMER_MODEL` to a local model path.
- OpenAI GPT insights require `OPENAI_API_KEY` when `generate_insights=true`. If
  the key is missing or the API call fails, the analysis run fails. Set
  `generate_insights=false` for a no-OpenAI demo run.
- SQLite and in-process jobs are local-first choices. For production, use PostgreSQL
  and a real worker queue.

## Video Demo

The requested video demo can be recorded in Ukrainian using this flow:

1. Show `docker compose up --build` or `make run`.
2. Create a one-shot review analysis job.
3. Poll the job status until completed.
4. Open metrics, sentiment-rating, keywords, insights, CSV, and dashboard endpoints.
5. Show `reports/sample_report.md` and `reports/sample_dashboard.html`.

## Specification

The detailed implementation plan is documented in
[docs/specification.md](docs/specification.md).
