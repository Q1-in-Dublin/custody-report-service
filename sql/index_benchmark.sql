-- 1M-row table for index experiments (separate from holdings)
CREATE TABLE holdings_big AS
SELECT (ARRAY['Pershing', 'Citi', 'BNY'])[1 + floor(random() * 3)::int] AS custodian,
       'XX' || lpad(g::text, 10, '0') AS isin,
       round((random() * 1000)::numeric, 6) AS quantity,
       round((random() * 500)::numeric, 6) AS price,
       (ARRAY['USD', 'EUR', 'GBP'])[1 + floor(random() * 3)::int] AS currency
FROM generate_series(1, 1000000) AS g;

-- Before: Parallel Seq Scan, ~33 ms (scans all 1M rows)
EXPLAIN ANALYZE SELECT * FROM holdings_big WHERE isin = 'XX0000777777';

CREATE INDEX idx_holdings_big_isin ON holdings_big (isin);

-- After: Index Scan, ~0.1 ms (about 300x faster; 1 match out of 1M, high cardinality)
EXPLAIN ANALYZE SELECT * FROM holdings_big WHERE isin = 'XX0000777777';

-- Low cardinality: only 3 currencies, about 1/3 of rows match.
-- The planner picks a Bitmap Heap Scan (~75 ms) and the index barely helps, so it is not kept.
-- CREATE INDEX idx_holdings_big_currency ON holdings_big (currency);
-- EXPLAIN ANALYZE SELECT * FROM holdings_big WHERE currency = 'USD';