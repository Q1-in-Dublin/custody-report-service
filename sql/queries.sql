-- Top 5 most expensive holdings
SELECT * FROM holdings ORDER BY price DESC LIMIT 5;


-- USD holdings priced above 400
SELECT custodian, isin, quantity, price
FROM holdings
WHERE currency = 'USD' and price > 400
ORDER BY PRICE DESC;

-- Total value per custodian (should match truth.json)
SELECT custodian, SUM(quantity*price) as total FROM holdings GROUP BY custodian;

-- Custodian/currency groups worth more than 3,000,000
SELECT custodian, currency , SUM(quantity*price) AS total
FROM holdings
GROUP BY custodian, currency
HAVING SUM(quantity*price) > 3000000;