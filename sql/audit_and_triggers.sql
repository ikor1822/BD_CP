BEGIN;

-- 1. Таблица журнала аудита
CREATE TABLE IF NOT EXISTS audit_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name VARCHAR(63) NOT NULL,
    record_id BIGINT NOT NULL,
    operation VARCHAR(10) NOT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actor VARCHAR(120) NOT NULL DEFAULT CURRENT_USER,
    old_data JSONB,
    new_data JSONB,

    CONSTRAINT chk_audit_log_operation
        CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE'))
);

-- 2. Универсальная триггерная функция аудита
CREATE OR REPLACE FUNCTION fn_audit_row_changes()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_actor VARCHAR(120);
    v_record_id BIGINT;
    v_old JSONB;
    v_new JSONB;
BEGIN
    v_actor := NULLIF(current_setting('app.actor', true), '');
    IF v_actor IS NULL THEN
        v_actor := CURRENT_USER::VARCHAR(120);
    END IF;

    IF TG_OP = 'INSERT' THEN
        v_record_id := NEW.id;
        v_old := NULL;
        v_new := to_jsonb(NEW);

        INSERT INTO audit_log (table_name, record_id, operation, actor, old_data, new_data)
        VALUES (TG_TABLE_NAME, v_record_id, TG_OP, v_actor, v_old, v_new);

        RETURN NEW;

    ELSIF TG_OP = 'UPDATE' THEN
        v_record_id := NEW.id;
        v_old := to_jsonb(OLD);
        v_new := to_jsonb(NEW);

        IF v_old IS DISTINCT FROM v_new THEN
            INSERT INTO audit_log (table_name, record_id, operation, actor, old_data, new_data)
            VALUES (TG_TABLE_NAME, v_record_id, TG_OP, v_actor, v_old, v_new);
        END IF;

        RETURN NEW;

    ELSIF TG_OP = 'DELETE' THEN
        v_record_id := OLD.id;
        v_old := to_jsonb(OLD);
        v_new := NULL;

        INSERT INTO audit_log (table_name, record_id, operation, actor, old_data, new_data)
        VALUES (TG_TABLE_NAME, v_record_id, TG_OP, v_actor, v_old, v_new);

        RETURN OLD;
    END IF;

    RETURN NULL;
END;
$$;

-- 3. Подключаем аудит к двум значимым сущностям: orders и payments
DROP TRIGGER IF EXISTS trg_audit_orders ON orders;
CREATE TRIGGER trg_audit_orders
AFTER INSERT OR UPDATE OR DELETE
ON orders
FOR EACH ROW
EXECUTE FUNCTION fn_audit_row_changes();

DROP TRIGGER IF EXISTS trg_audit_payments ON payments;
CREATE TRIGGER trg_audit_payments
AFTER INSERT OR UPDATE OR DELETE
ON payments
FOR EACH ROW
EXECUTE FUNCTION fn_audit_row_changes();

-- 4. Дополнительно: автоматическая запись в order_status_history при смене статуса заказа
CREATE OR REPLACE FUNCTION fn_log_order_status_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO order_status_history (order_id, old_status, new_status, changed_by, comment)
        VALUES (NEW.id, NULL, NEW.status, NEW.manager_id, 'Создание заказа');
        RETURN NEW;

    ELSIF TG_OP = 'UPDATE' AND OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO order_status_history (order_id, old_status, new_status, changed_by, comment)
        VALUES (NEW.id, OLD.status, NEW.status, NEW.manager_id, 'Изменение статуса заказа');
        RETURN NEW;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_log_order_status_change ON orders;
CREATE TRIGGER trg_log_order_status_change
AFTER INSERT OR UPDATE OF status
ON orders
FOR EACH ROW
EXECUTE FUNCTION fn_log_order_status_change();

COMMIT;
