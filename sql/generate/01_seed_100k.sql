-- Шаг 1. Отключаем триггеры бизнес-проверок на время генерации
ALTER TABLE orders DISABLE TRIGGER trg_check_bay_availability;
ALTER TABLE payments DISABLE TRIGGER trg_check_payment_total;

-- Шаг 2. Генерация синтетических данных
BEGIN;

DROP TABLE IF EXISTS tmp_clients;
DROP TABLE IF EXISTS tmp_bays;
DROP TABLE IF EXISTS tmp_cars;
DROP TABLE IF EXISTS tmp_orders;

INSERT INTO clients (full_name, phone, email, created_at)
SELECT
    'Bench Client #' || g,
    '+7999' || lpad(g::text, 7, '0'),
    'bench_client_' || g || '@example.local',
    now() - ((g % 730) || ' days')::interval
FROM generate_series(1, 10000) AS g
ON CONFLICT DO NOTHING;

CREATE TEMP TABLE tmp_clients AS
SELECT id, row_number() OVER (ORDER BY id) AS rn
FROM clients;

CREATE TEMP TABLE tmp_bays AS
SELECT id, row_number() OVER (ORDER BY id) AS rn
FROM work_bays;

WITH params AS (
    SELECT (SELECT count(*) FROM tmp_clients) AS c_cnt
),
src AS (
    SELECT
        g,
        ((g - 1) % GREATEST((SELECT c_cnt FROM params), 1)) + 1 AS c_rn
    FROM generate_series(1, 20000) AS g
)
INSERT INTO cars (client_id, vin, license_plate, brand, model, year, mileage)
SELECT
    tc.id,
    'WVW' || lpad(src.g::text, 14, '0'),
    'A' || lpad((src.g % 999 + 1)::text, 3, '0') || 'AA',
    (ARRAY['Toyota', 'Hyundai', 'Kia', 'VW', 'Skoda'])[((src.g - 1) % 5) + 1],
    'Model-' || ((src.g % 12) + 1),
    (2008 + (src.g % 18))::smallint,
    10000 + (src.g % 200) * 1000
FROM src
JOIN tmp_clients tc ON tc.rn = src.c_rn
ON CONFLICT DO NOTHING;

CREATE TEMP TABLE tmp_cars AS
SELECT id, row_number() OVER (ORDER BY id) AS rn
FROM cars;

WITH params AS (
    SELECT
        GREATEST((SELECT count(*) FROM tmp_cars), 1) AS car_cnt,
        GREATEST((SELECT count(*) FROM tmp_bays), 1) AS bay_cnt
),
base AS (
    SELECT
        g,
        ((g - 1) % (SELECT car_cnt FROM params)) + 1 AS car_rn,
        CASE
            WHEN (SELECT count(*) FROM tmp_bays) > 0
                THEN ((g - 1) % (SELECT bay_cnt FROM params)) + 1
            ELSE NULL
        END AS bay_rn,
        CASE
            WHEN g % 10 = 0 THEN 'cancelled'
            WHEN g % 5 = 0 THEN 'in_progress'
            ELSE 'closed'
        END AS status,
        (ARRAY['website', 'staff'])[((g - 1) % 2) + 1] AS booking_source,
        timestamp '2020-01-01 08:00:00' + (g * interval '3 hours') AS sched_start
    FROM generate_series(1, 120000) AS g
)
INSERT INTO orders (
    car_id,
    manager_id,
    bay_id,
    status,
    booking_source,
    scheduled_start,
    scheduled_end,
    completed_at,
    created_at
)
SELECT
    tcar.id,
    NULL,
    tbay.id,
    base.status,
    base.booking_source,
    base.sched_start,
    base.sched_start + interval '2 hours',
    CASE
        WHEN base.status = 'closed' THEN base.sched_start + interval '2 hours'
        ELSE NULL
    END,
    base.sched_start - interval '1 day'
FROM base
JOIN tmp_cars tcar ON tcar.rn = base.car_rn
LEFT JOIN tmp_bays tbay ON tbay.rn = base.bay_rn;

CREATE TEMP TABLE tmp_orders AS
SELECT id, row_number() OVER (ORDER BY id) AS rn
FROM orders;

WITH params AS (
    SELECT GREATEST((SELECT count(*) FROM tmp_orders), 1) AS o_cnt
),
src AS (
    SELECT
        g,
        ((g - 1) % (SELECT o_cnt FROM params)) + 1 AS o_rn
    FROM generate_series(1, 100000) AS g
)
INSERT INTO payments (order_id, amount, method, status, paid_at)
SELECT
    to_ord.id,
    (500 + (src.g % 25) * 250)::numeric(12,2),
    (ARRAY['card', 'cash', 'transfer'])[((src.g - 1) % 3) + 1],
    'paid',
    now() - ((src.g % 730) || ' days')::interval
FROM src
JOIN tmp_orders to_ord ON to_ord.rn = src.o_rn;

COMMIT;

-- Шаг 3. Возвращаем триггеры
ALTER TABLE orders ENABLE TRIGGER trg_check_bay_availability;
ALTER TABLE payments ENABLE TRIGGER trg_check_payment_total;

-- Шаг 4. Отдельно (в автокоммите) обновляем статистику
VACUUM ANALYZE clients;
VACUUM ANALYZE cars;
VACUUM ANALYZE orders;
VACUUM ANALYZE payments;

-- Шаг 5. Контроль состояния триггеров и объёма данных
SELECT tgrelid::regclass AS tbl, tgname, tgenabled
FROM pg_trigger
WHERE tgrelid IN ('orders'::regclass, 'payments'::regclass)
  AND NOT tgisinternal
ORDER BY tbl, tgname;

SELECT 'clients' AS tbl, count(*) FROM clients
UNION ALL SELECT 'cars', count(*) FROM cars
UNION ALL SELECT 'orders', count(*) FROM orders
UNION ALL SELECT 'payments', count(*) FROM payments;