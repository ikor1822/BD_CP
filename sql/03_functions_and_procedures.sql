BEGIN;

-- 1. Функция расчёта общей стоимости заказа (услуги + запчасти)
CREATE OR REPLACE FUNCTION fn_calculate_order_total(p_order_id BIGINT)
RETURNS NUMERIC(12, 2)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_services_total NUMERIC(12, 2);
    v_parts_total    NUMERIC(12, 2);
BEGIN
    -- Проверяем, существует ли заказ
    IF NOT EXISTS (SELECT 1 FROM orders WHERE id = p_order_id) THEN
        RAISE EXCEPTION 'Заказ с ID % не найден', p_order_id
            USING ERRCODE = 'P0002';
    END IF;

    SELECT COALESCE(SUM(quantity * price_at_order), 0)::NUMERIC(12, 2)
    INTO v_services_total
    FROM order_services
    WHERE order_id = p_order_id;

    SELECT COALESCE(SUM(quantity * price_at_order), 0)::NUMERIC(12, 2)
    INTO v_parts_total
    FROM order_parts
    WHERE order_id = p_order_id;

    RETURN (v_services_total + v_parts_total)::NUMERIC(12, 2);
END;
$$;

-- 2. Процедура регистрации платежа с контролем остатка и опциональным закрытием заказа
CREATE OR REPLACE PROCEDURE proc_register_payment(
    p_order_id BIGINT,
    p_amount NUMERIC(12, 2),
    p_method VARCHAR(20),
    p_close_if_paid BOOLEAN DEFAULT FALSE
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_order_status     VARCHAR(20);
    v_scheduled_start  TIMESTAMP;
    v_order_total      NUMERIC(12, 2);
    v_paid_total       NUMERIC(12, 2);
    v_remaining        NUMERIC(12, 2);
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 THEN
        RAISE EXCEPTION 'Сумма платежа должна быть больше нуля (передано: %)', p_amount
            USING ERRCODE = '22023';
    END IF;

    SELECT status, scheduled_start
    INTO v_order_status, v_scheduled_start
    FROM orders
    WHERE id = p_order_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Заказ с ID % не найден', p_order_id
            USING ERRCODE = 'P0002';
    END IF;

    IF v_order_status = 'cancelled' THEN
        RAISE EXCEPTION 'Нельзя провести оплату по отменённому заказу %', p_order_id
            USING ERRCODE = '22023';
    END IF;

    v_order_total := fn_calculate_order_total(p_order_id);

    SELECT COALESCE(SUM(amount), 0)::NUMERIC(12, 2)
    INTO v_paid_total
    FROM payments
    WHERE order_id = p_order_id
      AND status = 'paid';

    v_remaining := (v_order_total - v_paid_total)::NUMERIC(12, 2);

    IF p_amount > v_remaining THEN
        RAISE EXCEPTION
            'Платёж (%) превышает остаток к оплате (%) по заказу % (итого: %, уже оплачено: %)',
            p_amount, v_remaining, p_order_id, v_order_total, v_paid_total
            USING ERRCODE = '22023';
    END IF;

    INSERT INTO payments (order_id, amount, method, status, paid_at)
    VALUES (p_order_id, p_amount, p_method, 'paid', CURRENT_TIMESTAMP);

    IF p_close_if_paid AND (v_paid_total + p_amount) >= v_order_total THEN
        UPDATE orders
        SET status = 'closed',
            completed_at = GREATEST(COALESCE(completed_at, CURRENT_TIMESTAMP), v_scheduled_start)
        WHERE id = p_order_id;
    END IF;
END;
$$;

COMMIT;

CALL proc_register_payment(3, 1500.00, 'cash', TRUE);

SELECT id, status, completed_at FROM orders WHERE id = 3;
SELECT * FROM payments WHERE order_id = 3 ORDER BY id;