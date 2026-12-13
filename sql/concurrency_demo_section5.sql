-- 0. подготовка контрольного заказа
BEGIN;

INSERT INTO orders (car_id, status, booking_source, scheduled_start, scheduled_end)
VALUES (1, 'in_progress', 'staff', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP + interval '2 hours')
RETURNING id AS test_order_id;

INSERT INTO order_services (order_id, service_id, quantity, price_at_order)
VALUES (<ORDER_ID>, 1, 1, 2000.00);

COMMIT;

SELECT order_id, order_status, order_total, paid_total, balance_due, payment_status
FROM v_order_financial_summary
WHERE order_id = <ORDER_ID>;


-- 1. Конкурентный прогон в двух независимых сессиях
-- a
BEGIN;
CALL proc_register_payment(<ORDER_ID>, 1500.00, 'card', FALSE);
-- 2. Попытка конкурентной оплаты того же заказа
-- b
BEGIN;
CALL proc_register_payment(<ORDER_ID>, 1000.00, 'cash', FALSE);
-- 3. Проверка блокировки в реальном времени
-- c
SELECT
    blocked.pid AS blocked_pid,
    blocked.query AS blocked_query,
    blocking.pid AS blocking_pid,
    blocking.query AS blocking_query,
    now() - blocked.query_start AS wait_duration
FROM pg_stat_activity blocked
JOIN pg_stat_activity blocking
  ON blocking.pid = ANY(pg_blocking_pids(blocked.pid));


-- ----------------------------------------------------------------------------
-- 4. Фиксация первой транзакции
-- a
COMMIT;
-- 5. Корректный откат аварийной транзакции
-- b
ROLLBACK;
-- ab
-- 1. Итоговый баланс заказа
SELECT order_id, order_status, order_total, paid_total, balance_due, payment_status
FROM v_order_financial_summary
WHERE order_id = <ORDER_ID>;

-- 2. Список платежей по заказу
SELECT id, order_id, amount, method, status, paid_at
FROM payments
WHERE order_id = <ORDER_ID>
ORDER BY id;

-- 3. Журнал аудита
SELECT id, table_name, record_id, operation, changed_at, actor, new_data
FROM audit_log
WHERE table_name = 'payments'
  AND (new_data->>'order_id')::bigint = <ORDER_ID>
ORDER BY id;

-- 1. Успешная доплата оставшихся 500.00 и закрытие заказа:
BEGIN;
CALL proc_register_payment(<ORDER_ID>, 500.00, 'card', TRUE);
COMMIT;

SELECT order_id, order_status, order_total, paid_total, balance_due, payment_status
FROM v_order_financial_summary
WHERE order_id = <ORDER_ID>;

SELECT id, order_id, old_status, new_status, changed_at, comment
FROM order_status_history
WHERE order_id = <ORDER_ID>
ORDER BY id;

-- 2. Некорректная операция (переплата 100.00 по уже оплаченному заказу):
BEGIN;
CALL proc_register_payment(<ORDER_ID>, 100.00, 'cash', FALSE);

ROLLBACK;

-- Очистка контрольного заказа после снятия логов
BEGIN;
DELETE FROM payments WHERE order_id = <ORDER_ID>;
DELETE FROM order_services WHERE order_id = <ORDER_ID>;
DELETE FROM orders WHERE id = <ORDER_ID>;
COMMIT;