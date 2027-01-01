# Design notes

How each part works and why. For an overview, see the [README](../README.md).

## Validation

ISIN format and check digit (Luhn), ISO valuation dates, currency codes, numeric fields, `nan`/`inf`, numbers that `NUMERIC(20, 6)` would round or reject, non-positive prices, missing columns and short CSV rows. Invalid rows raise a single error type and are skipped with a warning.

## Exact money arithmetic

Quantities, prices and totals use `Decimal`, end to end from CSV to PostgreSQL `NUMERIC`.

## Synthetic data generator

Deterministic (the same seed gives the same files), with a configurable share of rows corrupted in five different ways.

## Ground truth

`truth.json` with per-custodian totals and the exact line numbers that must be skipped.

## Report writers

Excel (one sheet per custodian plus a summary) and PDF (one section per custodian and valuation date, with totals).

## Reading PDFs

Text is extracted with pdfplumber in layout mode, which keeps column positions, so an empty cell shows up as a gap instead of disappearing. A file that isn't a PDF, or one with a scanned page, is rejected before any LLM call, because there is no way to tell how many rows the scanned page held.

`GeminiExtractor` turns that text into typed rows behind an `Extractor` protocol, so another model can replace it. The SDK's own retries are off because the worker already retries.

A PDF can hold several custodians, so it is uploaded without one and each section's own name is used. The worker ends its transaction before calling the model, so it doesn't hold a database connection for up to two minutes. Each call logs the model, duration and token counts, but never the report text.

## Reviewing PDF rows

A model can return a wrong number that still looks valid, so the numbers are checked against each other. Quantity times price must equal the value printed on the row, and the values in a section must add up to its printed total, both within 0.01. The prompt tells the model to copy these numbers and never calculate them. That is only a request, which is why both checks exist.

If a section doesn't match its total, or has no total to compare with, the whole section is held, because there is no way to tell which row is wrong or missing. If only one row fails a check, or names a custodian or currency the database doesn't know, that row is held and the rest are loaded. Loading and holding happen in the same transaction. Held rows are stored in `review_items` as the model returned them, so a review doesn't need another model call.

`GET /reviews` lists what is waiting. `POST /reviews/{id}/approve` takes the corrected rows, runs the same row checks on them and loads them. If a row still fails, the API returns `422` with the reason and the item stays in the queue. The section total isn't checked again, because the reviewer's reading of the report overrides it. `POST /reviews/{id}/reject` closes an item without loading anything. Both change an item only while it is `pending`, so a second request gets `404`.

An item is visible to every API key with access to the job. `GET /jobs/{id}` shows how many are still waiting in `reviews_pending`; it is counted on each request, so it can't go out of date. `rows_skipped` is the number of rows not loaded when the job ran, including held ones, and doesn't change after a review.

## CLI

`generate`, `report`, `create-key`, `worker`, `sweep` and `deliver` commands.

## PostgreSQL load

Holdings are upserted in one transaction on `(custodian_id, isin, valuation_date)`. Loading the same file again changes nothing; a corrected file for the same date updates the rows it contains, but rows missing from it are not removed yet (see [Known limitations](#known-limitations)).

## Database rules

NOT NULL, CHECK and foreign-key constraints mirror the Python validation, custodians are normalised into their own table, and the whole schema is built by Alembic migrations from an empty database.

Pooled connections are checked before use (`pool_pre_ping`), so a connection dropped by a database restart is replaced instead of failing a request. The cost is one small extra round trip each time a connection is taken from the pool.

## REST API

`POST /documents` accepts a holdings CSV and returns `202 Accepted` with a job id and a `Location: /jobs/{id}` header; `GET /jobs/{id}` shows the job status (`pending`, `processing`, `done` or `failed`) and, once done, the rows loaded and every skipped line with its reason; `GET /holdings` lists holdings with filters and pagination; `GET /holdings/{custodian_id}/{isin}/{valuation_date}` returns one. Errors share one format: `{"error": {"code", "message", "details"}}`. Uploads accept an optional `Idempotency-Key` header: a retry with the same key and the same file replays the first response (same status code and body), the same key with a different file returns `422`, and a key whose first request is still running returns `409`. Keys are scoped to the API key that sent them. A job is visible only to the API keys that uploaded its file; anyone else gets `404`.

## Caching

`GET /holdings` pages are cached in Redis (cache-aside) for 5 minutes. The cache key holds a version number that is bumped after a load commits, so older pages are no longer read. If Redis is unavailable, the API reads from PostgreSQL. The list is ordered by its primary key, so the list query for the first page reads only the rows it returns ([ADR 0001](adr/0001-order-holdings-by-primary-key.md)). Median latency for a page of 50 rows is 8.4 ms on a miss (44.3 ms before the ordering change) and 3.1 ms on a hit: about 100,000 synthetic holdings, Docker on a laptop, 20 sequential requests each; concurrent load was not measured.

## Rate limiting

Every request that passes API key authentication takes a token from that key's bucket in Redis (token bucket). By default a bucket holds 60 tokens and refills one per second; `DOC_RATE_LIMIT_CAPACITY` and `DOC_RATE_LIMIT_REFILL_PER_SECOND` change this. An empty bucket returns `429` with a `Retry-After` header in seconds. Reading, refilling and taking a token happen in one Lua script, so concurrent requests cannot spend the same token. `/health` is not limited. If Redis is unavailable, requests are let through and a warning is logged.

## Custodian layouts

Pershing, Citi and BNY each send different column names, date formats and number formats (`1.500,00`, `20261130`). Formats are declared as data and normalised with pandas into one canonical schema; a round-trip test covers every format.

## Upload safety

Each file is identified by the SHA-256 of its content: re-uploading returns the existing job (`200`) instead of creating a new one, the same content under another custodian is a conflict (`409`), and concurrent uploads of the same file are resolved by a `UNIQUE` constraint: the later request gets the existing job (covered by a test). Empty files, wrong layouts and non-UTF-8 files are rejected up front with `422`; Excel's UTF-8 BOM is accepted.

## API keys

Every `/holdings` and `/documents` request needs `Authorization: Bearer <key>`. Only the SHA-256 hash of a key is stored, keys can be revoked, and each key carries scopes (`holdings:read`, `documents:write`). A missing, unknown or revoked key returns `401` with `WWW-Authenticate: Bearer`; a valid key without the required scope returns `403`. Secret settings (database URL, storage secret key) are `SecretStr`, so printing or logging the settings never shows them.

## Object storage

The original file is stored in S3-compatible storage (MinIO) at `uploads/<sha256>.csv` before parsing, so rejected files are kept for audit.

## Background jobs

The API stores the file, records a `pending` job and commits before putting only the job id on a Redis queue. The worker claims a job with a conditional `UPDATE` (`pending` to `processing`), so a job is processed once even if it is delivered twice, then marks it `done` or `failed`. Each claim takes a lease and increments an attempt number; completing or failing a job requires the same attempt number, so a worker that lost its lease discards its results instead of overwriting the new owner's. Failed jobs show only safe validation messages; internal errors are logged, not returned. Transient failures (storage or database errors) go back to `pending` with exponential backoff (30 s, 1 min, 2 min, 4 min); invalid files, or a fifth failed attempt, end in `failed` with the last error, which acts as the dead-letter state. A sweeper re-enqueues jobs from PostgreSQL every 30 seconds: retries that are due, `processing` jobs whose lease expired, and `pending` jobs older than a minute whose queue entry was lost. It selects them with `FOR UPDATE SKIP LOCKED` and stamps `enqueued_at`, so two sweepers never pick the same job and a job it just enqueued is not enqueued again for two minutes; claiming a job clears the stamp.

## Webhooks

An API key can register an `https://` webhook URL (`create-key --webhook-url`); the server generates a `whsec_` secret and shows it once. When a job ends in `done` or `failed` (not when a retry is scheduled, and only if this worker's update actually changed the job), the worker records one delivery per API key with access to the job in a `webhook_deliveries` table, in the same transaction as the job result (transactional outbox): a crash cannot save one without the other. A separate deliverer process claims due rows one at a time with `FOR UPDATE SKIP LOCKED`, leases each for 60 seconds, checks that the key is still active, and posts `{"job_id", "status", "error"}` with a 10-second overall deadline. A failed send is retried after 30 s, 1 min, 2 min and 4 min, and the fifth failure marks the delivery `failed`. Keys revoked after the delivery was recorded are not sent to. Each request carries `X-Webhook-Timestamp` and `X-Webhook-Signature` = HMAC-SHA256 of `"{timestamp}.{body}"` over a canonical JSON body; receivers recompute it, compare with a constant-time check and reject old timestamps. Failures are logged with the host or delivery id and the status or error type, never the full URL, and do not stop other deliveries or change the job's result.

## Containers and CI

`docker compose up` starts PostgreSQL, MinIO, a one-shot migration job and the API (multi-stage image, non-root user). GitHub Actions runs `ruff`, `alembic upgrade head` and all unit and integration tests on every pull request, and CodeRabbit adds an AI review before merge. Locally, pre-commit hooks run `ruff` and a `gitleaks` secret scan before every commit.

## End-to-end check

An end-to-end test generates a 100-row CSV with 20% corrupted rows, runs the pipeline on it, and checks that the totals and skipped lines match `truth.json` exactly. Integration tests run the full request path against PostgreSQL, each inside a transaction that is rolled back at the end.

## Known limitations

- **Corrected files do not remove rows.** Re-uploading a corrected file for the same custodian and date updates the rows it contains, but a holding that was in the old file and is missing from the new one stays in the database. Replacing the whole snapshot in one transaction is planned.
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
- **Some extraction mistakes are not caught.** If the model leaves out a whole section, nothing in the remaining sections shows it. A held item also doesn't say which page it came from.
- **Reviews leave no record of who decided.** An item keeps what the model read and its final status, but not the corrected rows, the API key that closed it or the time. If a corrected row has no printed value, its quantity times price check is skipped.
- **A database error can put one row of data in the logs.** SQL parameters are hidden, but when PostgreSQL rejects a row it may quote that row in its own message. Rows are checked before the insert, so this should be rare.
- **Files uploaded before the jobs table have no job row.** Re-uploading one of them is treated as new work and fails in the worker on the documents hash. A data migration will create `done` jobs for existing documents.
