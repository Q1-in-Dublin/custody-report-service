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