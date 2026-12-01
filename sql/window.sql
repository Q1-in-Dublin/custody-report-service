-- Holdings priced above the overall average price (subquery)
SELECT custodian, isin, price
FROM holdings
WHERE price > (SELECT AVG(price) FROM holdings)
ORDER BY price DESC
LIMIT 5;

-- Total value per custodian in EUR (CTE)
WITH valued AS (
    SELECT h.custodian,
           h.isin,
           h.quantity * h.price * f.rate_to_eur AS value_eur
    FROM holdings h
    JOIN fx_rates f ON h.currency = f.currency
)
SELECT custodian, SUM(value_eur) AS total_eur
FROM valued
GROUP BY custodian
ORDER BY total_eur DESC;

-- Top 3 holdings by value per custodian
-- (a window result cannot be filtered in WHERE, so rank in a CTE and filter outside)
WITH ranked AS (
    SELECT custodian, isin, quantity * price AS value,
           RANK() OVER (PARTITION BY custodian ORDER BY quantity * price DESC) AS rnk
    FROM holdings
)
SELECT custodian, isin, value, rnk
FROM ranked
WHERE rnk <= 3
ORDER BY custodian, rnk;

-- Each holding's share of its custodian's total, and the running total (window aggregates)
SELECT custodian, isin,
       quantity * price AS value,
       SUM(quantity * price) OVER (PARTITION BY custodian) AS custodian_total,
       ROUND(100 * quantity * price
             / SUM(quantity * price) OVER (PARTITION BY custodian), 2) AS pct,
       SUM(quantity * price) OVER (
           PARTITION BY custodian
           ORDER BY quantity * price DESC
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS running_total
FROM holdings
ORDER BY custodian, value DESC
LIMIT 10;