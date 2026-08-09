SELECT *
FROM orders o
JOIN customers c
    ON o.customer_id = c.customer_id
WHERE YEAR(o.order_date) = 2026
AND c.country = 'India';