-- Q1: история заказов по авто и периоду с сортировкой
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, status, created_at
FROM orders
WHERE car_id = 4217
  AND created_at >= now() - interval '90 days'
ORDER BY created_at DESC;

-- Q2: агрегация оплат за последние 30 дней
EXPLAIN (ANALYZE, BUFFERS)
SELECT order_id, SUM(amount) AS total_paid
FROM payments
WHERE paid_at >= now() - interval '30 days'
GROUP BY order_id;

-- Q3: низкая селективность (ожидаем, что индекс может не использоваться — хороший кейс для защиты)
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, car_id, created_at
FROM orders
WHERE status = 'closed';