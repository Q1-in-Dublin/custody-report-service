# ADR 0001: Order the holdings list by its primary key

- Status: accepted
- Date: 2026-12-27

## Context

`GET /holdings` returned pages ordered by custodian name, ISIN and valuation date. The primary key index is ordered by custodian id, ISIN and valuation date, so PostgreSQL could not use it for the sort. For the first page of 50 rows it read 33,400 of about 100,000 rows and then sorted them.

On a cache miss the endpoint also runs `COUNT(*)` to return an exact `total`.

## Decision

Order the list by `custodian_id, isin, valuation_date`, the same order as the primary key. PostgreSQL reads the index in order and stops after 50 rows, with no sort step.

Keep the exact `COUNT(*)`.

## Alternatives considered

- **Keep ordering by name.** Easier to read, but an uncached page without a narrow filter reads and sorts tens of thousands of rows.
- **Replace `total` with a `has_more` flag.** Avoids counting, but breaks the response format for existing clients.
- **Return an estimated count.** Fast, but inaccurate and hard to apply to filtered queries.

## Consequences

Median latency for a page of 50 rows, 20 sequential requests, about 100,000 synthetic holdings, Docker on a laptop. Concurrent load was not measured.

| Request    | Before  | After  |
| ---------- | ------- | ------ |
| Cache miss | 44.3 ms | 8.4 ms |
| Cache hit  | 3.5 ms  | 3.1 ms |

- Clients now receive custodians in id order instead of name order.
- `COUNT(*)` is now the slowest query on a cache miss (9.7 ms under `EXPLAIN ANALYZE`, which adds timing overhead) and grows with the table.
- Large offsets still read and discard every skipped row.

Revisit the exact count when the table reaches about 1 million rows, where it would cost roughly ten times as much if it keeps scaling linearly.
