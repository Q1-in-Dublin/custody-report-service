# custody-report-service

A Python backend service that ingests custodian holdings reports, validates every row, stores them idempotently in PostgreSQL and serves them through a REST API. Bad rows are never silently dropped: each one is skipped with a line number and a reason.

> Status: **Module 3 of 6 complete; Module 4 in progress.** A containerised REST API (FastAPI, SQLAlchemy, Alembic, PostgreSQL, MinIO) accepts holdings files in each custodian's own CSV layout, deduplicates uploads, and runs lint, migrations and integration tests in CI. API keys are in place, and uploads are processed in the background by an RQ worker with retries and recovery; idempotency keys are in place, and signed webhooks are delivered from a transactional outbox with retries; the holdings list is cached in Redis requests are rate limited per API key, and webhook sends have an overall deadline; query optimisation is next (see [Roadmap](#roadmap)).

## Why

Investment operations teams receive holdings reports from several custodians, each in its own layout and file type. Turning them into one consistent dataset is often manual, and a single malformed row (a missing price, a broken ISIN, a thousands separator) can either crash a script or silently corrupt a total.

This project generalises that problem: every row is validated, bad rows are skipped and logged with the reason, and every run can be checked against a known ground truth.

## What works now

- **Validation** — ISIN format and check digit (Luhn), ISO valuation dates, numeric fields, `nan`/`inf`, non-positive prices, missing columns and short CSV rows. Invalid rows raise a single error type and are skipped with a warning.
- **Exact money arithmetic** — quantities, prices and totals use `Decimal`, end to end from CSV to PostgreSQL `NUMERIC`.
- **Synthetic data generator** — deterministic (same seed → same files), with a configurable share of rows corrupted in five different ways.
- **Ground truth** — `truth.json` with per-custodian totals and the exact line numbers that must be skipped.
- **Report writers** — Excel (one sheet per custodian plus a summary) and PDF (one section per custodian with totals).
- **CLI** — `generate`, `report`, `create-key`, `worker`, `sweep` and `deliver` commands.
- **PostgreSQL load** — holdings are upserted in one transaction on `(custodian_id, isin, valuation_date)`. Loading the same file again changes nothing; a corrected file for the same date updates the rows it contains, but rows missing from it are not removed yet (see [Known limitations](#known-limitations)).
- **Database rules** — NOT NULL, CHECK and foreign-key constraints mirror the Python validation, custodians are normalised into their own table, and the whole schema is built by Alembic migrations from an empty database.
- **REST API** — `POST /documents` accepts a holdings CSV and returns `202 Accepted` with a job id and a `Location: /jobs/{id}` header; `GET /jobs/{id}` shows the job status (`pending`, `processing`, `done` or `failed`) and, once done, the rows loaded and every skipped line with its reason; `GET /holdings` lists holdings with filters and pagination; `GET /holdings/{custodian_id}/{isin}/{valuation_date}` returns one. Errors share one format: `{"error": {"code", "message", "details"}}`. Uploads accept an optional `Idempotency-Key` header: a retry with the same key and the same file replays the first response (same status code and body), the same key with a different file returns `422`, and a key whose first request is still running returns `409`. Keys are scoped to the API key that sent them. A job is visible only to the API keys that uploaded its file; anyone else gets `404`.
- **Caching** — `GET /holdings` pages are cached in Redis (cache-aside) for 5 minutes. The cache key holds a version number that is bumped after a load commits, so older pages are no longer read. If Redis is unavailable, the API reads from PostgreSQL. The list is ordered by its primary key, so an uncached page reads only the rows it needs ([ADR 0001](docs/adr/0001-order-holdings-by-primary-key.md)). Median latency for a page of 50 rows is 8.4 ms on a miss (44.3 ms before the ordering change) and 3.1 ms on a hit: about 100,000 synthetic holdings, Docker on a laptop, 20 sequential requests each; concurrent load was not measured.
- **Rate limiting** — every request that passes API key authentication takes a token from that key's bucket in Redis (token bucket). By default a bucket holds 60 tokens and refills one per second; `DOC_RATE_LIMIT_CAPACITY` and `DOC_RATE_LIMIT_REFILL_PER_SECOND` change this. An empty bucket returns `429` with a `Retry-After` header in seconds. Reading, refilling and taking a token happen in one Lua script, so concurrent requests cannot spend the same token. `/health` is not limited. If Redis is unavailable, requests are let through and a warning is logged.
- **Custodian layouts** — Pershing, Citi and BNY each send different column names, date formats and number formats (`1.500,00`, `20261130`). Formats are declared as data and normalised with pandas into one canonical schema; a round-trip test covers every format.
- **Upload safety** — each file is identified by the SHA-256 of its content: re-uploading returns the existing job (`200`) instead of creating a new one, the same content under another custodian is a conflict (`409`), and concurrent uploads of the same file are resolved by a `UNIQUE` constraint: the later request gets the existing job (covered by a test). Empty files, wrong layouts and non-UTF-8 files are rejected up front with `422`; Excel's UTF-8 BOM is accepted.
- **API keys** — every `/holdings` and `/documents` request needs `Authorization: Bearer <key>`. Only the SHA-256 hash of a key is stored, keys can be revoked, and each key carries scopes (`holdings:read`, `documents:write`). A missing, unknown or revoked key returns `401` with `WWW-Authenticate: Bearer`; a valid key without the required scope returns `403`. Secret settings (database URL, storage secret key) are `SecretStr`, so printing or logging the settings never shows them.
- **Object storage** — the original file is stored in S3-compatible storage (MinIO) at `uploads/<sha256>.csv` before parsing, so rejected files are kept for audit.
- **Background jobs** — the API stores the file, records a `pending` job and commits before putting only the job id on a Redis queue. The worker claims a job with a conditional `UPDATE` (`pending` → `processing`), so a job is processed once even if it is delivered twice, then marks it `done` or `failed`. Each claim takes a lease and increments an attempt number; completing or failing a job requires the same attempt number, so a worker that lost its lease discards its results instead of overwriting the new owner's. Failed jobs show only safe validation messages; internal errors are logged, not returned. Transient failures (storage or database errors) go back to `pending` with exponential backoff (30 s, 1 min, 2 min, 4 min); invalid files, or a fifth failed attempt, end in `failed` with the last error, which acts as the dead-letter state. A sweeper re-enqueues jobs from PostgreSQL every 30 seconds: retries that are due, `processing` jobs whose lease expired, and `pending` jobs older than a minute whose queue entry was lost. It selects them with `FOR UPDATE SKIP LOCKED` and stamps `enqueued_at`, so two sweepers never pick the same job and a job it just enqueued is not enqueued again for two minutes; claiming a job clears the stamp.
- **Webhooks** — an API key can register an `https://` webhook URL (`create-key --webhook-url`); the server generates a `whsec_` secret and shows it once. When a job ends in `done` or `failed` (not when a retry is scheduled, and only if this worker's update actually changed the job), the worker records one delivery per API key with access to the job in a `webhook_deliveries` table, in the same transaction as the job result (transactional outbox): a crash cannot save one without the other. A separate deliverer process claims due rows one at a time with `FOR UPDATE SKIP LOCKED`, leases each for 60 seconds, checks that the key is still active, and posts `{"job_id", "status", "error"}` with a 10-second overall deadline. A failed send is retried after 30 s, 1 min, 2 min and 4 min, and the fifth failure marks the delivery `failed`. Keys revoked after the delivery was recorded are not sent to. Each request carries `X-Webhook-Timestamp` and `X-Webhook-Signature` = HMAC-SHA256 of `"{timestamp}.{body}"` over a canonical JSON body; receivers recompute it, compare with a constant-time check and reject old timestamps. Failures are logged with the host or delivery id and the status or error type, never the full URL, and do not stop other deliveries or change the job's result.
- **Containers and CI** — `docker compose up` starts PostgreSQL, MinIO, a one-shot migration job and the API (multi-stage image, non-root user). GitHub Actions runs `ruff`, `alembic upgrade head` and all unit and integration tests on every pull request, and CodeRabbit adds an AI review before merge. Locally, pre-commit hooks run `ruff` and a `gitleaks` secret scan before every commit.

An end-to-end test generates a 100-row CSV with 20% corrupted rows, runs the pipeline on it, and checks that the totals and skipped lines match `truth.json` exactly. Integration tests run the full request path against PostgreSQL, each inside a transaction that is rolled back at the end.

## Quick start

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and Docker (for the database).

```bash
git clone https://github.com/Q1-in-Dublin/custody-report-service.git
cd custody-report-service
uv sync
cp .env.example .env

# Generate a synthetic dataset: CSV with injected errors, ground truth, Excel and PDF
uv run custody-report generate --rows 50 --seed 42 --errors 0.1 --out-dir out

# Build a report from any holdings CSV
uv run custody-report report out/holdings.csv --format pdf --out out/from-csv.pdf
```

### Run the service with Docker Compose

PostgreSQL 17, MinIO and the API all run in Docker. Set `POSTGRES_PASSWORD`, `MINIO_ROOT_*` and `DOC_STORAGE_*` in `.env`, then:

```bash
docker compose up -d --build
curl http://127.0.0.1:8000/health    # {"status":"ok"}
```

Compose starts the services in order:

| Service   | Role                                                                                      |
| --------- | ----------------------------------------------------------------------------------------- |
| `db`      | PostgreSQL; a healthcheck (`pg_isready`) marks it ready                                   |
| `storage` | MinIO (S3-compatible object storage); console at http://127.0.0.1:9001                    |
| `migrate` | Runs `alembic upgrade head` once the database is healthy, then exits                      |
| `redis`   | Redis, the job queue broker; append-only persistence, `redis-cli ping` healthcheck       |
| `api`     | FastAPI on port 8000; starts only after `migrate` exits successfully. Docs at `/docs`     |
| `worker`  | RQ worker (`custody-report worker`) that processes jobs from the `uploads` queue          |
| `sweeper` | Re-enqueues stuck and due jobs from PostgreSQL every 30 s (`custody-report sweep`)       |
| `deliverer` | Sends recorded webhooks, checking for due ones every 5 s (`custody-report deliver`)     |

Inside the Compose network the API reaches the database at `db:5432` and MinIO at `storage:9000`; `compose.yaml` overrides `DOC_DATABASE_URL` and `DOC_STORAGE_ENDPOINT` for the containers, so `.env` keeps the `localhost` values used when running on the host.

The schema is built entirely by Alembic: the baseline migration creates `fx_rates`, `custodians` and `holdings` with their constraints and seed data, and later migrations add the `valuation_date` index and the `documents` and `api_keys` tables.

Load a seeded synthetic dataset (safe to run repeatedly):

```bash
uv run python -m custody_report_service.db
```

To start from scratch:

```bash
docker compose down -v   # deletes the database and object storage volumes
docker compose up -d --build
```

### Run the API on the host (development)

```bash
docker compose up -d db storage redis
uv run alembic upgrade head
uv run uvicorn custody_report_service.api:app --reload
```

### Authentication

Every endpoint except `/health` needs an API key. Create one with the CLI; the key is printed once and only its hash is stored:

```bash
uv run custody-report create-key --name local-dev --scope holdings:read --scope documents:write
# optional: add --webhook-url https://example.com/hook to receive signed job webhooks
# Created API key 1 (local-dev)
# crs_...
# Store it now. It cannot be shown again.
```

Send it as a bearer token:

```bash
export KEY='crs_...'
curl -H "Authorization: Bearer $KEY" http://127.0.0.1:8000/holdings
```

| Scope             | Grants                                  |
| ----------------- | --------------------------------------- |
| `holdings:read`   | `GET /holdings` and `GET /holdings/...` |
| `documents:write` | `POST /documents`                       |

To revoke a key, set `revoked_at`; the row is kept for audit:

```bash
docker compose exec db psql -U postgres -d docpipeline -c "UPDATE api_keys SET revoked_at = now() WHERE id = 1"
```

## Development

```bash
uv run pre-commit install   # once per clone: runs ruff check --fix, ruff format and gitleaks on every commit
uv run pytest          # 99 unit tests; 66 integration tests skipped without TEST_DATABASE_URL
uv run ruff check .
uv run ruff format --check .
```

### Integration tests

Integration tests run the full request path (router → service → repository → PostgreSQL) against a separate `docpipeline_test` database. Object storage is stubbed, and the queue is replaced by an in-process fake that runs the job immediately, so a test can upload a file and then read the finished job. They are skipped when `TEST_DATABASE_URL` is not set. The rate limiter tests run the Lua script on a real Redis and are skipped when `TEST_REDIS_URL` is not set.

One-time setup:

```bash
docker compose exec db createdb -U postgres docpipeline_test
export TEST_DB_URL=$(grep '^DOC_DATABASE_URL=' .env | cut -d= -f2- | sed 's#/docpipeline$#/docpipeline_test#')
DOC_DATABASE_URL=$TEST_DB_URL uv run alembic upgrade head
```

Run:

```bash
docker compose up -d db redis
TEST_REDIS_URL=redis://localhost:6379/15 TEST_DATABASE_URL=$TEST_DB_URL uv run pytest tests/integration -v
```

## Known limitations

- **Corrected files do not remove rows.** Re-uploading a corrected file for the same custodian and date updates the rows it contains, but a holding that was in the old file and is missing from the new one stays in the database. Replacing the whole snapshot in one transaction is planned after Module 4.
- **Idempotency keys never expire, and jobs created before access control have no owner.** Stored keys and responses are kept forever, and jobs uploaded before `job_access` existed are visible to nobody. An expiry sweep and a backfill migration are planned. If two requests race on the same file without the same key, the losing request gets the existing job but its key's response is not stored, so a retry with that key is processed again (with the same result).
- **A failed sweep delays its jobs by up to two minutes.** The sweeper stamps `enqueued_at` and commits before putting jobs on the queue. If Redis fails part-way, the jobs it could not enqueue keep their stamp and are picked up again only after two minutes. While Redis is down nothing can be enqueued anyway, so clearing the stamps would add another failure path for little gain.
- **Processing order is not enforced across jobs.** With more than one worker, an original file can finish after its correction and overwrite the corrected values. Recording which upload each holding came from, and only letting newer uploads overwrite it, is planned with the snapshot replacement above.
- **The holdings list can be stale for up to 5 minutes.** This happens if bumping the cache version fails or the process stops between the commit and the bump, or if holdings are edited directly in the database. Only the list endpoint is cached.
- **Webhooks can arrive more than once.** Delivery is at-least-once: if the deliverer stops after sending but before recording the result, the receiver processes a request but answers after the 10-second deadline, or a very slow DNS lookup outlasts the 60-second lease, the delivery is sent again. Receivers should treat `job_id` and `status` as the deduplication key. Finished rows are never deleted.
- **A slow receiver can delay other webhooks.** The deliverer sends one request at a time. Each network wait is capped at 5 seconds and each send at 10 seconds in total, so a slow receiver holds up the deliveries behind it for up to 10 seconds per attempt. DNS lookups are the exception: they run in a thread that cannot be cancelled, so a slow lookup can hold a send past the deadline. It no longer holds up job processing.
- **Unauthenticated requests are not rate limited.** The limit is per API key, so requests with a missing or wrong key are not counted, and a wrong key still costs a database lookup. Protection against floods belongs in a reverse proxy, which this project does not include.
- **The rate limit is not enforced while Redis is down.** The limiter fails open to keep the API available.
- **Webhook URLs and secrets.** URLs must parse as `https://` with a host, but private network addresses are not blocked, and the secret is stored in plain text because the server needs it to sign.
- **An idempotency key can stay stuck at `409`.** If putting the job on the queue fails after the key and the job were committed, the response is never stored, so retries with that key keep returning `409`. The job itself is picked up by the sweeper. A fix is planned.
- **Files uploaded before the jobs table have no job row.** Re-uploading one of them is treated as new work and fails in the worker on the documents hash. A data migration will create `done` jobs for existing documents.

## Roadmap

| Module | Adds                                                                                     |
| ------ | ---------------------------------------------------------------------------------------- |
| 1 ✅   | Synthetic report generator, validation, Excel/PDF writers, CLI                           |
| 2 ✅   | Load reports into PostgreSQL without duplicates                                          |
| 3 ✅   | FastAPI upload API, SQLAlchemy and Alembic migrations, object storage, CI                |
| 4 🔄   | API keys, async processing, idempotency, webhooks, caching and rate limiting             |
| 5      | LLM extraction from PDFs, validation rules, accuracy evaluation against the ground truth |
| 6      | AWS deployment with Terraform, logging and metrics                                       |
