-- Day 26: constraints and normalization
-- Run after schema.sql. Existing rows are checked when each constraint is added.

-- 1. NOT NULL on every column
ALTER TABLE holdings
    ALTER COLUMN custodian SET NOT NULL,
    ALTER COLUMN isin SET NOT NULL,
    ALTER COLUMN quantity SET NOT NULL,
    ALTER COLUMN price SET NOT NULL,
    ALTER COLUMN currency SET NOT NULL;

-- 2. CHECK constraints
-- quantity has no CHECK: negative positions (short) are allowed, same as Python.
-- TODO: Python from_row does not check price > 0 yet. Align it.
ALTER TABLE holdings
    ADD CONSTRAINT holdings_price_positive CHECK (price > 0);

-- Format only. The Luhn check digit stays in Python (validation.is_valid_isin).
ALTER TABLE holdings
    ADD CONSTRAINT holdings_isin_format CHECK (isin ~ '^[A-Z]{2}[A-Z0-9]{9}[0-9]$');

-- 3. FK: currency must exist in fx_rates.
-- Stops the silent row drop in the EUR JOIN at load time instead of report time.
ALTER TABLE holdings
    ADD CONSTRAINT holdings_currency_fk
        FOREIGN KEY (currency) REFERENCES fx_rates (currency);

-- Experiments (each INSERT run alone, autocommit):
--   NULL custodian            -> rejected (not-null)
--   price -5                  -> rejected (holdings_price_positive)
--   lowercase isin            -> rejected (holdings_isin_format)
--   currency 'KRW'            -> rejected (holdings_currency_fk)
--   valid format, bad Luhn    -> ACCEPTED: DB checks shape only
--   price NULL, currency NULL -> ACCEPTED before NOT NULL was added:
--       CHECK passes on NULL (NULL > 0 is UNKNOWN, not FALSE)
--       FK skips NULL
--     -> "value must exist" needs NOT NULL, not CHECK or FK

-- 4. Normalization: custodians table
-- Custodian name was copied on every holdings row (update anomaly on rename,
-- no place to store per-custodian facts like an ops email).
CREATE TABLE custodians (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,  -- UNIQUE alone allows many NULLs
    agent_email TEXT                   -- format validated in Python
);

INSERT INTO custodians (name)
SELECT DISTINCT custodian FROM holdings;

-- Expand: add the id column, backfill, then constrain.
ALTER TABLE holdings ADD COLUMN custodian_id INTEGER;

UPDATE holdings AS h
SET custodian_id = c.id
FROM custodians AS c
WHERE h.custodian = c.name;

-- Verify before constraining: must be 0
SELECT COUNT(*) FROM holdings WHERE custodian_id IS NULL;

ALTER TABLE holdings
    ALTER COLUMN custodian_id SET NOT NULL,
    ADD CONSTRAINT holdings_custodian_fk
        FOREIGN KEY (custodian_id) REFERENCES custodians (id);

-- TODO (contract step): move queries.sql, window.sql, reconcile.sql to
-- JOIN custodians, then: ALTER TABLE holdings DROP COLUMN custodian;
-- TODO (w6-3): holdings has no PRIMARY KEY. (custodian_id, isin) has no
-- duplicates today, but real feeds repeat per as_of_date and account.