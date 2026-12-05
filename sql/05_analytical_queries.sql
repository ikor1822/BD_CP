-- ============================================================================
-- 1. Клиенты и их суммарные затраты (включая клиентов без заказов — LEFT JOIN)
-- ============================================================================
SELECT
    c.id AS client_id,
    c.full_name,
    c.phone,
    COUNT(DISTINCT car.id) AS cars_count,
    COUNT(DISTINCT ofs.order_id) AS orders_count,
    COALESCE(SUM(ofs.order_total), 0)::NUMERIC(12, 2) AS total_spent,
    COALESCE(SUM(ofs.balance_due), 0)::NUMERIC(12, 2) AS total_debt
FROM clients c
LEFT JOIN cars car ON car.client_id = c.id
LEFT JOIN v_order_financial_summary ofs ON ofs.car_id = car.id
GROUP BY c.id, c.full_name, c.phone
ORDER BY total_spent DESC, c.id;


-- ============================================================================
-- 2. Категории услуг с выручкой от 2000 руб. (GROUP BY + HAVING)
-- ============================================================================
SELECT
    s.category,
    COUNT(os.id) AS positions_count,
    SUM(os.quantity) AS total_units,
    SUM(os.quantity * os.price_at_order)::NUMERIC(12, 2) AS category_revenue
FROM order_services os
JOIN services s ON s.id = os.service_id
JOIN orders o ON o.id = os.order_id
WHERE o.status <> 'cancelled'
GROUP BY s.category
HAVING SUM(os.quantity * os.price_at_order) >= 2000.00
ORDER BY category_revenue DESC;


-- ============================================================================
-- 3. Запчасти, которые ещё ни разу не использовались в заказах (NOT EXISTS)
-- ============================================================================
SELECT
    p.id,
    p.sku,
    p.name,
    p.manufacturer,
    p.stock_qty,
    p.sale_price
FROM parts p
WHERE NOT EXISTS (
    SELECT 1
    FROM order_parts op
    WHERE op.part_id = p.id
)
ORDER BY p.id;


-- ============================================================================
-- 4. Заказы с ненулевым долгом, по которым уже был хотя бы один платёж (EXISTS)
-- ============================================================================
SELECT
    ofs.order_id,
    ofs.order_status,
    ofs.order_total,
    ofs.paid_total,
    ofs.balance_due
FROM v_order_financial_summary ofs
WHERE ofs.balance_due > 0
  AND EXISTS (
      SELECT 1
      FROM payments pay
      WHERE pay.order_id = ofs.order_id
        AND pay.status = 'paid'
  )
ORDER BY ofs.balance_due DESC, ofs.order_id;


-- ============================================================================
-- 5. Запчасти дороже средней цены по своей категории (скалярный подзапрос)
-- ============================================================================
SELECT
    p.id,
    p.sku,
    p.name,
    p.manufacturer,
    p.sale_price,
    p.stock_qty
FROM parts p
WHERE p.sale_price > (
    SELECT AVG(p2.sale_price)
    FROM parts p2
    WHERE p2.manufacturer = p.manufacturer
)
ORDER BY p.sale_price DESC;


-- ============================================================================
-- 6. Рейтинг заказов по сумме и доля в общем обороте (оконные функции)
-- ============================================================================
SELECT
    ofs.order_id,
    ofs.order_status,
    ofs.order_total,
    ROW_NUMBER() OVER (ORDER BY ofs.order_total DESC, ofs.order_id) AS row_num,
    RANK() OVER (ORDER BY ofs.order_total DESC) AS cost_rank,
    SUM(ofs.order_total) OVER (ORDER BY ofs.order_id) AS cumulative_total,
    CASE
        WHEN SUM(ofs.order_total) OVER () > 0
            THEN ROUND((ofs.order_total / SUM(ofs.order_total) OVER ()) * 100, 2)
        ELSE 0
    END AS share_pct
FROM v_order_financial_summary ofs
WHERE ofs.order_status <> 'cancelled'
ORDER BY cost_rank, ofs.order_id;


-- ============================================================================
-- 7. ОТЧЁТ №1 (многоэтапный CTE + LAG): динамика выручки и оплат по дням
-- ============================================================================
WITH daily_orders AS (
    SELECT
        DATE(o.created_at) AS report_date,
        COUNT(*) AS orders_created,
        COALESCE(SUM(ofs.order_total), 0)::NUMERIC(12, 2) AS billed_amount
    FROM orders o
    JOIN v_order_financial_summary ofs ON ofs.order_id = o.id
    WHERE o.status <> 'cancelled'
    GROUP BY DATE(o.created_at)
),
daily_payments AS (
    SELECT
        DATE(COALESCE(paid_at, CURRENT_TIMESTAMP)) AS report_date,
        COALESCE(SUM(amount), 0)::NUMERIC(12, 2) AS collected_amount
    FROM payments
    WHERE status = 'paid'
    GROUP BY DATE(COALESCE(paid_at, CURRENT_TIMESTAMP))
),
combined_daily AS (
    SELECT
        COALESCE(d.report_date, p.report_date) AS report_date,
        COALESCE(d.orders_created, 0) AS orders_created,
        COALESCE(d.billed_amount, 0)::NUMERIC(12, 2) AS billed_amount,
        COALESCE(p.collected_amount, 0)::NUMERIC(12, 2) AS collected_amount
    FROM daily_orders d
    FULL OUTER JOIN daily_payments p ON p.report_date = d.report_date
)
SELECT
    report_date,
    orders_created,
    billed_amount,
    collected_amount,
    (billed_amount - collected_amount)::NUMERIC(12, 2) AS day_gap,
    LAG(billed_amount) OVER (ORDER BY report_date) AS prev_day_billed,
    (billed_amount - COALESCE(LAG(billed_amount) OVER (ORDER BY report_date), 0))::NUMERIC(12, 2) AS delta_vs_prev_day,
    SUM(collected_amount) OVER (ORDER BY report_date) AS running_collected_total
FROM combined_daily
ORDER BY report_date;


-- ============================================================================
-- 8. ОТЧЁТ №2 (многоэтапный CTE): ABC/статусная аналитика клиентов и долгов
-- ============================================================================
WITH client_metrics AS (
    SELECT
        c.id AS client_id,
        c.full_name,
        COUNT(DISTINCT ofs.order_id) AS orders_count,
        COALESCE(SUM(ofs.order_total), 0)::NUMERIC(12, 2) AS total_billed,
        COALESCE(SUM(ofs.paid_total), 0)::NUMERIC(12, 2) AS total_paid,
        COALESCE(SUM(ofs.balance_due), 0)::NUMERIC(12, 2) AS total_due
    FROM clients c
    LEFT JOIN cars car ON car.client_id = c.id
    LEFT JOIN v_order_financial_summary ofs ON ofs.car_id = car.id AND ofs.order_status <> 'cancelled'
    GROUP BY c.id, c.full_name
),
ranked_clients AS (
    SELECT
        *,
        SUM(total_billed) OVER () AS grand_billed,
        DENSE_RANK() OVER (ORDER BY total_billed DESC) AS spend_rank
    FROM client_metrics
)
SELECT
    client_id,
    full_name,
    orders_count,
    total_billed,
    total_paid,
    total_due,
    spend_rank,
    CASE
        WHEN grand_billed = 0 THEN 'C'
        WHEN (total_billed / grand_billed) >= 0.30 THEN 'A'
        WHEN (total_billed / grand_billed) >= 0.10 THEN 'B'
        ELSE 'C'
    END AS client_segment
FROM ranked_clients
ORDER BY spend_rank, client_id;