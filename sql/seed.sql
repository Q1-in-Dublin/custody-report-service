-- Seed data loaded on first DB start (docker-entrypoint-initdb.d).
INSERT INTO fx_rates (currency, rate_to_eur) VALUES
    ('USD', 0.92),
    ('EUR', 1.00),
    ('GBP', 1.17);

INSERT INTO custodians (name) VALUES
    ('Pershing'),
    ('Citi'),
    ('BNY');