-- Day 28: valuation date and primary key for idempotent loads
-- A holding is identified by custodian, ISIN and valuation date.
-- Note: assumes an empty holdings table (fresh compose DB). On a table with
-- existing rows, NOT NULL fails: add the column as nullable, backfill the
-- dates, then SET NOT NULL (same expand steps as custodian_id).
ALTER TABLE holdings ADD valuation_date DATE NOT NULL;
ALTER TABLE holdings
    ADD CONSTRAINT holdings_pkey PRIMARY KEY (custodian_id, isin, valuation_date);

