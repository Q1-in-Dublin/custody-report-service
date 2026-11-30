-- custodian: TEXT (no fixed length; TEXT and VARCHAR perform the same in PostgreSQL)
-- isin: CHAR(12) only limits the length (shorter values are space-padded);
--       format and check digit are validated in Python with is_valid_isin
-- quantity, price: NUMERIC(20, 6), not DOUBLE PRECISION, to avoid float rounding in money totals
-- currency: CHAR(3) for ISO 4217 codes
CREATE TABLE holdings (
    custodian  TEXT,
    isin       CHAR(12),
    quantity   NUMERIC(20, 6),
    price      NUMERIC(20, 6),
    currency   CHAR(3)
);


-- fx_rates: one rate per currency (PRIMARY KEY), used to convert holdings to EUR
CREATE TABLE fx_rates (
    currency     CHAR(3) PRIMARY KEY,
    rate_to_eur  NUMERIC(20, 8) NOT NULL
);


-- Currencies without an FX rate (must be empty before computing EUR totals)
SELECT h.currency, COUNT(*)
FROM holdings h
LEFT JOIN fx_rates f ON h.currency = f.currency
WHERE f.currency IS NULL
GROUP BY h.currency;

-- Total value per custodian in EUR
SELECT h.custodian, SUM(h.quantity * h.price * f.rate_to_eur) AS total_eur
FROM holdings h
JOIN fx_rates f ON h.currency = f.currency
GROUP BY h.custodian
ORDER BY total_eur DESC;