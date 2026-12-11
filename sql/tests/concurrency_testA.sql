BEGIN;
CALL proc_register_payment(1, 1000.00, 'card', FALSE);

COMMIT;

SELECT order_id, order_total, paid_total, balance_due, payment_status
FROM v_order_financial_summary
WHERE order_id = 1;