-- Custodian names live in custodians; holdings refer to them by custodian_id.

-- Top 5 most expensive holdings
SELECT * FROM holdings ORDER BY price DESC LIMIT 5;


-- USD holdings priced above 400
SELECT c.name AS custodian, h.isin, h.quantity, h.price
FROM holdings h
JOIN custodians c ON c.id = h.custodian_id
WHERE h.currency = 'USD' AND h.price > 400
ORDER BY h.price DESC;

-- Total value per custodian (should match truth.json)
SELECT c.name AS custodian, SUM(h.quantity * h.price) AS total
FROM holdings h
JOIN custodians c ON c.id = h.custodian_id
GROUP BY c.name;

-- Custodian/currency groups worth more than 3,000,000
SELECT c.name AS custodian, h.currency, SUM(h.quantity * h.price) AS total
FROM holdings h
JOIN custodians c ON c.id = h.custodian_id
GROUP BY c.name, h.currency
HAVING SUM(h.quantity * h.price) > 3000000;
