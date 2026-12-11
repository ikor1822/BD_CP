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
    o.bay_id,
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
    car.brand,
    car.model,
    car.year AS car_year,
    car.mileage,
    wb.name AS bay_name,
    emp.full_name AS manager_name,
    ofs.services_total,
    ofs.parts_total,
    ofs.order_total,
    ofs.paid_total,
    ofs.balance_due,
    ofs.payment_status
FROM orders o
JOIN cars car ON car.id = o.car_id
JOIN clients c ON c.id = car.client_id
LEFT JOIN work_bays wb ON wb.id = o.bay_id
LEFT JOIN employees emp ON emp.id = o.manager_id
LEFT JOIN v_order_financial_summary ofs ON ofs.order_id = o.id;

-- 3. Материализованное представление: эффективность механиков и боксов
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_mechanic_and_bay_performance AS
WITH order_service_rev AS (
    SELECT
        os.mechanic_id,
        o.bay_id,
        o.id AS order_id,
        o.status,
        SUM(os.quantity * os.price_at_order)::NUMERIC(12, 2) AS service_revenue,
        SUM(os.quantity * srv.norm_hours)::NUMERIC(10, 2) AS total_norm_hours
    FROM order_services os
    JOIN orders o ON o.id = os.order_id
    JOIN services srv ON srv.id = os.service_id
    WHERE o.status <> 'cancelled'
    GROUP BY os.mechanic_id, o.bay_id, o.id, o.status
)
SELECT
    COALESCE(e.id, 0) AS mechanic_id,
    COALESCE(e.full_name, 'Не назначен') AS mechanic_name,
    COALESCE(e.role, 'unassigned') AS mechanic_role,
    COALESCE(wb.name, 'Без бокса') AS bay_name,
    COUNT(DISTINCT osr.order_id) AS orders_count,
    COALESCE(SUM(osr.service_revenue), 0)::NUMERIC(12, 2) AS service_revenue,
    COALESCE(SUM(osr.total_norm_hours), 0)::NUMERIC(10, 2) AS total_norm_hours,
    RANK() OVER (ORDER BY COALESCE(SUM(osr.service_revenue), 0) DESC) AS revenue_rank
FROM order_service_rev osr
LEFT JOIN employees e ON e.id = osr.mechanic_id
LEFT JOIN work_bays wb ON wb.id = osr.bay_id
GROUP BY e.id, e.full_name, e.role, wb.name;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_mech_bay_perf_unique
ON mv_mechanic_and_bay_performance (mechanic_id, bay_name);

-- 4. Функция обновления материализованного представления
CREATE OR REPLACE FUNCTION fn_refresh_analytics_views()
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW mv_mechanic_and_bay_performance;
END;
$$;

COMMIT;
