# custody-report-service

[![CI](https://github.com/Q1-in-Dublin/custody-report-service/actions/workflows/ci.yml/badge.svg)](https://github.com/Q1-in-Dublin/custody-report-service/actions/workflows/ci.yml)

A backend service that loads holdings files from custodian banks (CSV or PDF) into PostgreSQL and serves them over a REST API. Bad rows are skipped, and the client is told which ones and why. Doubtful PDF rows wait for a person to check them.

## Example

This file has four rows. Line 3 has no price and line 5 has a wrong ISIN check digit.

```csv
Security ID,Value Date,Qty,Unit Price,CCY
US0378331005,30/11/2026,"1.200,00","189,50",USD
US5949181045,30/11/2026,"350,00",,USD
IE00B4L5Y983,30/11/2026,"2.000,00","92,15",EUR
US0378331006,30/11/2026,"10,00","189,50",USD
```

After uploading it, `GET /jobs/1` returns (shortened):

```json
{
  "status": "done",
  "filename": "citi_sample.csv",
  "result": {
    "rows_loaded": 2,
    "rows_skipped": 2,
    "reviews_pending": 0,
    "skipped": [
      { "line": 3, "reason": "invalid number: quantity='350.00', price=''" },
      { "line": 5, "reason": "Invalid isin ='US0378331006'" }
    ]
  }
}
```

## The problem

Every custodian sends its own column names, date formats and number formats. In the file above, `1.200,00` means one thousand two hundred. One missing price or misread separator can crash a script, or quietly change a total that someone relies on.

I work with custodian files in my day job, where every bank uses a different layout. I built this project to solve that problem as a proper backend service and to learn how to make one reliable. It contains no company code or data. All data here is synthetic.

**Stack:** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL, Redis, RQ, MinIO, Docker, GitHub Actions

## How it works

```mermaid
flowchart LR
  C[Client] -->|upload CSV or PDF| A[API]
  A -->|202 + job id| C
  A -->|original file| S[(MinIO)]
  A -->|job| DB[(PostgreSQL)]
  A -->|job id| Q[(Redis queue)]
  Q --> W[Worker]
  W -->|PDF text| G[Gemini]
  G -->|rows as JSON| W
  W -->|holdings + result| DB
  D[Deliverer] -->|reads pending webhooks| DB
  D -->|signed webhook| H[Client's server]
```

1. The API stores the original file, checks its layout, saves a job and returns `202` with a job id.
2. A worker reads the file and loads the valid rows in one transaction. CSV files are parsed directly. For a PDF, the worker extracts the text and asks Gemini for the rows, then checks them with the same rules as CSV rows. It also checks that quantity times price gives the printed value, and that each section adds up to its printed total. Rows that fail wait in a review queue, where a person corrects and approves them or rejects them.
3. The client polls `GET /jobs/{id}` or receives a signed webhook when the job ends.

## Design decisions

**Job state lives in PostgreSQL. Redis only carries job ids.** If a worker crashes or the queue is lost, the job is still in the database and gets picked up again. The cost is an extra process, the sweeper, that looks for stuck jobs every 30 seconds.

**Webhooks are saved in the same transaction as the job result, then sent by a separate process.** A crash can't lose one. The cost is that a client may receive the same webhook twice and has to ignore the repeat.

**The holdings list is sorted by its primary key.** It used to be sorted by custodian name, which made PostgreSQL read 33,400 rows to return 50. The cost is that custodians now come back in id order ([ADR 0001](docs/adr/0001-order-holdings-by-primary-key.md)).

More detail on each part is in [docs/design.md](docs/design.md).

## Results

Median time to fetch a page of 50 holdings:

| | |
| --- | --- |
| Before changing the sort order | 44.3 ms |
| After | 8.4 ms |
| Cached in Redis | 3.1 ms |

Measured with 20 requests, one after another, on a laptop with Docker and about 100,000 rows. I haven't measured concurrent load.

There are 214 tests. The 82 integration tests run against a real PostgreSQL or Redis, with file storage, the job queue and the LLM replaced by fakes. One test builds a file with 20% broken rows and checks that the totals and skipped lines match the known answer exactly.

## Run it

You need Docker, Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Q1-in-Dublin/custody-report-service.git
cd custody-report-service
uv sync
cp .env.example .env    # then set the passwords in .env
docker compose up -d --build
```

Create an API key and upload the sample file:

```bash
uv run custody-report create-key --name local --scope holdings:read --scope documents:write
export KEY='crs_...'    # the key printed above
curl -H "Authorization: Bearer $KEY" -F file=@data/citi_sample.csv "http://127.0.0.1:8000/documents?custodian=Citi"
curl -H "Authorization: Bearer $KEY" http://127.0.0.1:8000/jobs/1    # use the job_id returned above
```

Interactive API docs are at http://127.0.0.1:8000/docs. For running tests and local development, see [docs/development.md](docs/development.md).

## Known limits

- PDF extraction has only been tried on one simple synthetic layout, and its accuracy hasn't been measured properly yet.
- If a corrected file leaves out a holding, the old row stays in the database.
- Webhooks can arrive more than once, so receivers need to ignore repeats.
- Webhook URLs that point to private network addresses aren't blocked yet.

The full list is in [docs/design.md](docs/design.md#known-limitations).

## How I used AI

I used Claude as a tutor. It explained each concept and gave me partly finished code, which I completed, tested and debugged. It also made some fixes and drafted most of the documentation. CodeRabbit reviews every pull request, and I decide which findings to fix and which to document as known limits.

## Next

Measuring extraction accuracy on harder PDF layouts. After that, deployment to AWS.
