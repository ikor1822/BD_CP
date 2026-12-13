BEGIN;

-- 1. Обычное представление №1: финансовая сводка по заказ-нарядам
CREATE OR REPLACE VIEW v_order_financial_summary AS
WITH services_agg AS (
    SELECT
        order_id,
        COALESCE(SUM(quantity * price_at_order), 0)::NUMERIC(12, 2) AS services_total,
        COALESCE(SUM(quantity), 0) AS services_count
    FROM order_services
    GROUP BY order_id
),
parts_agg AS (
    SELECT
        order_id,
        COALESCE(SUM(quantity * price_at_order), 0)::NUMERIC(12, 2) AS parts_total,
        COALESCE(SUM(quantity), 0) AS parts_qty
    FROM order_parts
    GROUP BY order_id
),
payments_agg AS (
    SELECT
        order_id,
        COALESCE(SUM(amount) FILTER (WHERE status = 'paid'), 0)::NUMERIC(12, 2) AS paid_total,
        COALESCE(SUM(amount) FILTER (WHERE status = 'pending'), 0)::NUMERIC(12, 2) AS pending_total
    FROM payments
    GROUP BY order_id
)
SELECT
    o.id AS order_id,
    o.status AS order_status,
    o.booking_source,
    o.scheduled_start,
    o.scheduled_end,
    o.completed_at,
    o.car_id,
    o.manager_id,
    COALESCE(s.services_total, 0)::NUMERIC(12, 2) AS services_total,
    COALESCE(p.parts_total, 0)::NUMERIC(12, 2) AS parts_total,
    (COALESCE(s.services_total, 0) + COALESCE(p.parts_total, 0))::NUMERIC(12, 2) AS order_total,
    COALESCE(pay.paid_total, 0)::NUMERIC(12, 2) AS paid_total,
    COALESCE(pay.pending_total, 0)::NUMERIC(12, 2) AS pending_total,
    GREATEST(
        (COALESCE(s.services_total, 0) + COALESCE(p.parts_total, 0)) - COALESCE(pay.paid_total, 0),
        0
    )::NUMERIC(12, 2) AS balance_due,
    CASE
        WHEN (COALESCE(s.services_total, 0) + COALESCE(p.parts_total, 0)) = 0 THEN 'free'
        WHEN COALESCE(pay.paid_total, 0) >= (COALESCE(s.services_total, 0) + COALESCE(p.parts_total, 0)) THEN 'paid'
        WHEN COALESCE(pay.paid_total, 0) > 0 THEN 'partial'
        ELSE 'unpaid'
    END AS payment_status
FROM orders o
LEFT JOIN services_agg s ON s.order_id = o.id
LEFT JOIN parts_agg p ON p.order_id = o.id
LEFT JOIN payments_agg pay ON pay.order_id = o.id;

-- 2. Обычное представление №2: история обслуживания автомобилей и клиентов
CREATE OR REPLACE VIEW v_car_service_history AS
SELECT
    o.id AS order_id,
    o.created_at AS order_created_at,
    o.scheduled_start,
    o.completed_at,
    o.status AS order_status,
    c.id AS client_id,
    c.full_name AS client_name,
    c.phone AS client_phone,
    car.id AS car_id,
    car.vin,
    car.license_plate,
    cm.brand,
    cm.model,
    car.year AS car_year,
    car.mileage,
    emp.full_name AS manager_name,
    ofs.services_total,
    ofs.parts_total,
    ofs.order_total,
    ofs.paid_total,
    ofs.balance_due,
    ofs.payment_status
FROM orders o
JOIN cars car ON car.id = o.car_id
JOIN car_models cm ON cm.id = car.model_id
JOIN clients c ON c.id = car.client_id
LEFT JOIN employees emp ON emp.id = o.manager_id
LEFT JOIN v_order_financial_summary ofs ON ofs.order_id = o.id;



-- 3. Аналитика №1: клиенты и их суммарные затраты.
CREATE OR REPLACE VIEW v_analytics_clients AS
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
GROUP BY c.id, c.full_name, c.phone;

-- 4. Аналитика №2: выручка по категориям услуг.
CREATE OR REPLACE VIEW v_analytics_service_categories AS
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
HAVING SUM(os.quantity * os.price_at_order) >= 2000.00;

-- 5. Аналитика №3: запчасти, которые ещё не использовались в заказах.
CREATE OR REPLACE VIEW v_analytics_unused_parts AS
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
);

-- 6. Аналитика №4: заказы с задолженностью, по которым уже был платёж.
CREATE OR REPLACE VIEW v_analytics_orders_with_debt AS
SELECT
    ofs.order_id,
    ofs.order_status,
    ofs.order_total,
    ofs.paid_total,
    ofs.balance_due
FROM v_order_financial_summary ofs
WHERE ofs.order_status NOT IN ('closed', 'cancelled')
  AND ofs.order_total > 0
  AND ofs.paid_total > 0
  AND ofs.paid_total < ofs.order_total;

-- 7. Аналитика №5: запчасти дороже средней цены по производителю.
CREATE OR REPLACE VIEW v_analytics_parts_above_average AS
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
);

-- 8. Аналитика №6: рейтинг заказов и доля в обороте.
CREATE OR REPLACE VIEW v_analytics_order_ranking AS
SELECT
    ofs.order_id,
    ofs.order_status,
    ofs.order_total,
    ROW_NUMBER() OVER (
        ORDER BY ofs.order_total DESC, ofs.order_id
    ) AS row_num,
    RANK() OVER (
        ORDER BY ofs.order_total DESC
    ) AS cost_rank,
    SUM(ofs.order_total) OVER (
        ORDER BY ofs.order_id
    ) AS cumulative_total,
    CASE
        WHEN SUM(ofs.order_total) OVER () > 0
        THEN ROUND(ofs.order_total / SUM(ofs.order_total) OVER () * 100, 2)
        ELSE 0
    END AS share_pct
FROM v_order_financial_summary ofs
WHERE ofs.order_status <> 'cancelled';

-- 9. Аналитика №7: динамика выручки и платежей по дням.
CREATE OR REPLACE VIEW v_analytics_daily_revenue AS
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
        DATE(COALESCE(p.paid_at, CURRENT_TIMESTAMP)) AS report_date,
        COALESCE(SUM(p.amount), 0)::NUMERIC(12, 2) AS collected_amount
    FROM payments p
    WHERE p.status = 'paid'
    GROUP BY DATE(COALESCE(p.paid_at, CURRENT_TIMESTAMP))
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
    (
        billed_amount -
        COALESCE(LAG(billed_amount) OVER (ORDER BY report_date), 0)
    )::NUMERIC(12, 2) AS delta_vs_prev_day,
    SUM(collected_amount) OVER (ORDER BY report_date) AS running_collected_total
FROM combined_daily;

-- 10. Аналитика №8: ABC-сегментация клиентов.
CREATE OR REPLACE VIEW v_analytics_abc_clients AS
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
    LEFT JOIN v_order_financial_summary ofs
        ON ofs.car_id = car.id AND ofs.order_status <> 'cancelled'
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
        WHEN total_billed / grand_billed >= 0.30 THEN 'A'
        WHEN total_billed / grand_billed >= 0.10 THEN 'B'
        ELSE 'C'
    END AS client_segment
FROM ranked_clients;

-- 11. Материализованное представление: эффективность механиков и боксов
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_mechanic_and_bay_performance AS
WITH order_service_rev AS (
    SELECT
        os.mechanic_id,
            o.id AS order_id,
        o.status,
        SUM(os.quantity * os.price_at_order)::NUMERIC(12, 2) AS service_revenue
    FROM order_services os
    JOIN orders o ON o.id = os.order_id
    WHERE o.status <> 'cancelled'
    GROUP BY os.mechanic_id, o.id, o.status
)
SELECT
    COALESCE(e.id, 0) AS mechanic_id,
    COALESCE(e.full_name, 'Не назначен') AS mechanic_name,
    COALESCE(e.role, 'unassigned') AS mechanic_role,
    'Не применяется'::VARCHAR(100) AS bay_name,
    COUNT(DISTINCT osr.order_id) AS orders_count,
    COALESCE(SUM(osr.service_revenue), 0)::NUMERIC(12, 2) AS service_revenue,
    RANK() OVER (ORDER BY COALESCE(SUM(osr.service_revenue), 0) DESC) AS revenue_rank
FROM order_service_rev osr
LEFT JOIN employees e ON e.id = osr.mechanic_id
GROUP BY e.id, e.full_name, e.role;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_mechanic_perf_unique
ON mv_mechanic_and_bay_performance (mechanic_id, bay_name);


-- 12. Материализованное представление: фактически полученная выручка по месяцам.
-- Учитываются только успешно проведённые платежи.
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_monthly_revenue AS
SELECT
    DATE_TRUNC('month', p.paid_at)::DATE AS revenue_month,
    COUNT(*) AS payments_count,
    COUNT(DISTINCT p.order_id) AS orders_count,
    SUM(p.amount)::NUMERIC(14, 2) AS monthly_revenue
FROM payments p
WHERE p.status = 'paid'
  AND p.paid_at IS NOT NULL
GROUP BY DATE_TRUNC('month', p.paid_at)::DATE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_monthly_revenue_month
ON mv_monthly_revenue (revenue_month);

-- 4. Функция обновления материализованного представления
CREATE OR REPLACE FUNCTION fn_refresh_analytics_views()
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW public.mv_mechanic_and_bay_performance;
    REFRESH MATERIALIZED VIEW public.mv_monthly_revenue;
END;
$$;
GRANT EXECUTE ON FUNCTION fn_refresh_analytics_views()
TO autoservice_app;
GRANT SELECT ON
    v_order_financial_summary,
    v_car_service_history,
    v_analytics_clients,
    v_analytics_service_categories,
    v_analytics_unused_parts,
    v_analytics_orders_with_debt,
    v_analytics_parts_above_average,
    v_analytics_order_ranking,
    v_analytics_daily_revenue,
    v_analytics_abc_clients,
    mv_mechanic_and_bay_performance,
    mv_monthly_revenue
TO autoservice_app;

COMMIT;
