-- 1. Индекс по FK для ускорения каскадов order_status_history
CREATE INDEX IF NOT EXISTS idx_order_status_history_order_id
    ON order_status_history (order_id);

-- 2. Временное отключение триггеров аудита и проверок на время очистки
ALTER TABLE orders DISABLE TRIGGER trg_audit_orders;
ALTER TABLE orders DISABLE TRIGGER trg_log_order_status_change;
ALTER TABLE orders DISABLE TRIGGER trg_order_status_stock;
ALTER TABLE orders DISABLE TRIGGER trg_check_order_fully_paid;
ALTER TABLE orders DISABLE TRIGGER trg_check_bay_availability;
ALTER TABLE payments DISABLE TRIGGER trg_audit_payments;
ALTER TABLE payments DISABLE TRIGGER trg_check_payment_total;

-- 3. Цикл удаления payments батчами по pay_ctid (снимаем RESTRICT по fk_payments_order)
DO $$
DECLARE
    v_deleted integer;
BEGIN
    DROP TABLE IF EXISTS tmp_rem_pay_ctids;

    CREATE TEMP TABLE tmp_rem_pay_ctids AS
    SELECT p.ctid AS pay_ctid
    FROM payments p
    JOIN orders o ON o.id = p.order_id
    JOIN cars c ON c.id = o.car_id
    WHERE c.vin LIKE 'WVW%';

    LOOP
        WITH chunk AS (
            SELECT pay_ctid
            FROM tmp_rem_pay_ctids
            LIMIT 25000
        ),
        del AS (
            DELETE FROM tmp_rem_pay_ctids t
            USING chunk c
            WHERE t.pay_ctid = c.pay_ctid
            RETURNING t.pay_ctid
        )
        DELETE FROM payments p
        USING del d
        WHERE p.ctid = d.pay_ctid;

        GET DIAGNOSTICS v_deleted = ROW_COUNT;
        EXIT WHEN v_deleted = 0;
    END LOOP;

    DROP TABLE IF EXISTS tmp_rem_pay_ctids;
END $$;

-- 4. Цикл удаления orders батчами по id (снимаем RESTRICT по fk_orders_car)
DO $$
DECLARE
    v_deleted integer;
BEGIN
    DROP TABLE IF EXISTS tmp_rem_orders;

    CREATE TEMP TABLE tmp_rem_orders AS
    SELECT o.id
    FROM orders o
    JOIN cars c ON c.id = o.car_id
    WHERE c.vin LIKE 'WVW%';

    LOOP
        WITH chunk AS (
            SELECT id
            FROM tmp_rem_orders
            LIMIT 10000
        ),
        del AS (
            DELETE FROM tmp_rem_orders t
            USING chunk c
            WHERE t.id = c.id
            RETURNING t.id
        )
        DELETE FROM orders o
        USING del d
        WHERE o.id = d.id;

        GET DIAGNOSTICS v_deleted = ROW_COUNT;
        EXIT WHEN v_deleted = 0;
    END LOOP;

    DROP TABLE IF EXISTS tmp_rem_orders;
END $$;

-- 5. Удаление синтетических cars и clients
BEGIN;

DELETE FROM cars
WHERE vin LIKE 'WVW%';

DELETE FROM clients
WHERE email LIKE 'bench\_client\_%@example.local' ESCAPE '\';

COMMIT;

-- 6. Возврат всех триггеров обратно
ALTER TABLE orders ENABLE TRIGGER trg_audit_orders;
ALTER TABLE orders ENABLE TRIGGER trg_log_order_status_change;
ALTER TABLE orders ENABLE TRIGGER trg_order_status_stock;
ALTER TABLE orders ENABLE TRIGGER trg_check_order_fully_paid;
ALTER TABLE orders ENABLE TRIGGER trg_check_bay_availability;
ALTER TABLE payments ENABLE TRIGGER trg_audit_payments;
ALTER TABLE payments ENABLE TRIGGER trg_check_payment_total;

-- 7. Отдельный шаг в автокоммите (НЕ внутри BEGIN/COMMIT и НЕ в DO-блоке):
VACUUM ANALYZE order_status_history, payments, orders, cars, clients;

-- 8. Проверка нулей по синтетике и состояния триггеров
SELECT count(*) AS rem_payments
FROM payments p
JOIN orders o ON o.id = p.order_id
JOIN cars c ON c.id = o.car_id
WHERE c.vin LIKE 'WVW%';

SELECT count(*) AS rem_orders
FROM orders o
JOIN cars c ON c.id = o.car_id
WHERE c.vin LIKE 'WVW%';

SELECT count(*) AS rem_cars
FROM cars
WHERE vin LIKE 'WVW%';

SELECT count(*) AS rem_clients
FROM clients
WHERE email LIKE 'bench\_client\_%@example.local' ESCAPE '\';

SELECT tgrelid::regclass AS tbl, tgname, tgenabled
FROM pg_trigger
WHERE tgrelid IN ('orders'::regclass, 'payments'::regclass)
  AND NOT tgisinternal
ORDER BY tbl, tgname;
