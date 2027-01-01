# Development

## Command line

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
| `documents:write` | `POST /documents` and `/reviews`        |

To revoke a key, set `revoked_at`; the row is kept for audit:

```bash
docker compose exec db psql -U postgres -d docpipeline -c "UPDATE api_keys SET revoked_at = now() WHERE id = 1"
```

## Development

```bash
uv run pre-commit install   # once per clone: runs ruff check --fix, ruff format and gitleaks on every commit
uv run pytest          # 134 unit tests; 84 integration tests skipped without TEST_DATABASE_URL
uv run ruff check .
uv run ruff format --check .
```

### Integration tests

Integration tests run the full request path (router to service to repository to PostgreSQL) against a separate `docpipeline_test` database. Object storage is stubbed, and the queue is replaced by an in-process fake that runs the job immediately, so a test can upload a file and then read the finished job. They are skipped when `TEST_DATABASE_URL` is not set. The rate limiter tests run the Lua script on a real Redis and are skipped when `TEST_REDIS_URL` is not set.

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
