-- Reconcile the pipeline's totals in PostgreSQL against the generator's ground truth (truth.json)
--
-- Prepare (in a normal terminal, not psql):
--   uv run doc-pipeline generate --rows 200 --seed 42 --errors 0 --out-dir out
--   docker cp out/truth.json docpg:/tmp/truth.json
-- holdings must contain the same dataset (see sql/schema.sql and the \copy step in the README / PR #11).


-- 1. Tables for the ground truth, unpacked from JSON (one value per cell)
-- (seed, custodian) as PRIMARY KEY: loading the same truth.json twice fails instead of doubling the totals
CREATE TABLE IF NOT EXISTS truth_totals (
    seed       INTEGER,
    custodian  TEXT,
    total      NUMERIC(20, 2),   -- truth.json totals are rounded to 2 dp
    PRIMARY KEY (seed, custodian)
);

-- skipped_lines is a list, so it gets its own table instead of a list in one cell
CREATE TABLE IF NOT EXISTS truth_skipped (
    seed     INTEGER,
    line_no  INTEGER,
    PRIMARY KEY (seed, line_no)
);


-- 2. Load truth.json (psql only: \set reads the file into a variable; keep it on its own line)
\set truth `cat /tmp/truth.json`

INSERT INTO truth_totals (seed, custodian, total)
SELECT (:'truth'::jsonb ->> 'seed')::int,
       t.key,
       t.value::numeric
FROM jsonb_each_text(:'truth'::jsonb -> 'totals') AS t;

INSERT INTO truth_skipped (seed, line_no)
SELECT (:'truth'::jsonb ->> 'seed')::int,
       s.value::int
FROM jsonb_array_elements_text(:'truth'::jsonb -> 'skipped_lines') AS s;


-- 3a. Full comparison: expected (truth) vs actual (holdings) per custodian
-- FULL OUTER JOIN keeps custodians that exist on only one side; an INNER JOIN would hide them
WITH actual AS (
    SELECT c.name AS custodian, ROUND(SUM(h.quantity * h.price), 2) AS total
    FROM holdings h
    JOIN custodians c ON c.id = h.custodian_id
    GROUP BY c.name
),
expected AS (
    SELECT custodian, total
    FROM truth_totals
    WHERE seed = 42
)
SELECT COALESCE(e.custodian, a.custodian) AS custodian,
       e.total AS expected,
       a.total AS actual,
       a.total - e.total AS diff
FROM expected e
FULL OUTER JOIN actual a ON a.custodian = e.custodian
ORDER BY custodian;


-- 3b. Mismatches only: zero rows means the pipeline matches the ground truth
-- IS DISTINCT FROM treats "one side is NULL" as different; "<> 0" on a NULL diff would miss it
WITH actual AS (
    SELECT c.name AS custodian, ROUND(SUM(h.quantity * h.price), 2) AS total
    FROM holdings h
    JOIN custodians c ON c.id = h.custodian_id
    GROUP BY c.name
),
expected AS (
    SELECT custodian, total
    FROM truth_totals
    WHERE seed = 42
)
SELECT COALESCE(e.custodian, a.custodian) AS custodian,
       e.total AS expected,
       a.total AS actual
FROM expected e
FULL OUTER JOIN actual a ON a.custodian = e.custodian
WHERE a.total IS DISTINCT FROM e.total;


-- Checked on 2026-12-01:
--   clean data           -> 3a: every diff 0.00, 3b: 0 rows
--   one Citi row deleted -> Citi diff -57394.40
--   extra 'Test' row     -> Test shows actual 100.00 with no expected value (only visible thanks to FULL OUTER JOIN)
--   (both changes made inside BEGIN ... ROLLBACK)
