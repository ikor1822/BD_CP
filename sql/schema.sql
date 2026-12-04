BEGIN;

-- КЛИЕНТЫ
CREATE TABLE clients (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(200) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    email VARCHAR(254) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);


 -- АВТОМОБИЛИ
 CREATE TABLE cars (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id BIGINT NOT NULL,
    vin VARCHAR(17) NOT NULL UNIQUE,
    license_plate VARCHAR(15) NOT NULL UNIQUE,
    brand VARCHAR(100) NOT NULL,
    model VARCHAR(100) NOT NULL,
    year SMALLINT NOT NULL,
    mileage INTEGER NOT NULL DEFAULT 0,

    CONSTRAINT fk_cars_client
        FOREIGN KEY (client_id)
        REFERENCES clients(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_cars_vin
        CHECK (vin ~ '^[A-HJ-NPR-Z0-9]{17}$'),

    CONSTRAINT chk_cars_year
        CHECK (year >= 1950),

    CONSTRAINT chk_cars_mileage
        CHECK (mileage >= 0)
);

-- СОТРУДНИКИ

CREATE TABLE employees (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(200) NOT NULL,
    role VARCHAR(20) NOT NULL,
    hourly_rate NUMERIC(10, 2) NOT NULL,
    hired_at DATE NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    CONSTRAINT chk_employees_role
        CHECK (role IN ('mechanic', 'manager', 'admin')),

    CONSTRAINT chk_employees_hourly_rate
        CHECK (hourly_rate > 0)
);


-- РАБОЧИЕ БОКСЫ
 CREATE TABLE work_bays (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    bay_type VARCHAR(100) NOT NULL,
    is_operational BOOLEAN NOT NULL DEFAULT TRUE
);

-- УСЛУГИ
 CREATE TABLE services (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    category VARCHAR(100) NOT NULL,
    base_price NUMERIC(10, 2) NOT NULL,
    norm_hours NUMERIC(5, 2) NOT NULL,

    CONSTRAINT chk_services_base_price
        CHECK (base_price > 0),

    CONSTRAINT chk_services_norm_hours
        CHECK (norm_hours > 0)
);


-- ЗАПЧАСТИ
CREATE TABLE parts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    manufacturer VARCHAR(100) NOT NULL,
    purchase_price NUMERIC(10, 2) NOT NULL,
    sale_price NUMERIC(10, 2) NOT NULL,
    stock_qty INTEGER NOT NULL DEFAULT 0,
    min_stock_qty INTEGER NOT NULL DEFAULT 0,

    CONSTRAINT chk_parts_purchase_price
        CHECK (purchase_price >= 0),

    CONSTRAINT chk_parts_sale_price
        CHECK (sale_price >= purchase_price),

    CONSTRAINT chk_parts_stock_qty
        CHECK (stock_qty >= 0),

    CONSTRAINT chk_parts_min_stock_qty
        CHECK (min_stock_qty >= 0)
);


-- ЗАКАЗЫ-НАРЯДЫ
CREATE TABLE orders (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    car_id BIGINT NOT NULL,
    manager_id BIGINT,
    bay_id BIGINT,
    status VARCHAR(20) NOT NULL DEFAULT 'new',
    booking_source VARCHAR(10) NOT NULL DEFAULT 'staff',
    scheduled_start TIMESTAMP NOT NULL,
    scheduled_end TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_orders_car
        FOREIGN KEY (car_id)
        REFERENCES cars(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_orders_manager
        FOREIGN KEY (manager_id)
        REFERENCES employees(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_orders_bay
        FOREIGN KEY (bay_id)
        REFERENCES work_bays(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_orders_status
        CHECK (status IN (
            'new',
            'diagnostics',
            'in_progress',
            'ready',
            'closed',
            'cancelled'
        )),

    CONSTRAINT chk_orders_booking_source
        CHECK (booking_source IN ('website', 'staff')),

    CONSTRAINT chk_orders_schedule
        CHECK (scheduled_end > scheduled_start),

    CONSTRAINT chk_orders_completed_at
        CHECK (completed_at IS NULL OR completed_at >= scheduled_start),
);


-- УСЛУГИ В ЗАКАЗАХ
 CREATE TABLE order_services (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id BIGINT NOT NULL,
    service_id BIGINT NOT NULL,
    mechanic_id BIGINT,
    quantity INTEGER NOT NULL DEFAULT 1,
    price_at_order NUMERIC(10, 2) NOT NULL,

    CONSTRAINT fk_order_services_order
        FOREIGN KEY (order_id)
        REFERENCES orders(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_order_services_service
        FOREIGN KEY (service_id)
        REFERENCES services(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT fk_order_services_mechanic
        FOREIGN KEY (mechanic_id)
        REFERENCES employees(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_order_services_quantity
        CHECK (quantity > 0),

    CONSTRAINT chk_order_services_price
        CHECK (price_at_order >= 0)
);


-- ЗАПЧАСТИ В ЗАКАЗАХ 
CREATE TABLE order_parts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id BIGINT NOT NULL,
    part_id BIGINT NOT NULL,
    quantity INTEGER NOT NULL,
    price_at_order NUMERIC(10, 2) NOT NULL,

    CONSTRAINT fk_order_parts_order
        FOREIGN KEY (order_id)
        REFERENCES orders(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_order_parts_part
        FOREIGN KEY (part_id)
        REFERENCES parts(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_order_parts_quantity
        CHECK (quantity > 0),

    CONSTRAINT chk_order_parts_price
        CHECK (price_at_order >= 0)
);


-- ПЛАТЕЖИ
CREATE TABLE payments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id BIGINT NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    method VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    paid_at TIMESTAMP,

    CONSTRAINT fk_payments_order
        FOREIGN KEY (order_id)
        REFERENCES orders(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_payments_amount
        CHECK (amount > 0),

    CONSTRAINT chk_payments_method
        CHECK (method IN ('cash', 'card', 'transfer')),

    CONSTRAINT chk_payments_status
        CHECK (status IN ('pending', 'paid', 'refunded'))
);


-- СЧЕТА ПО ЗАКАЗАМ
CREATE TABLE invoices (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id BIGINT NOT NULL UNIQUE,
    invoice_number VARCHAR(30) NOT NULL UNIQUE,
    issued_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_date DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'issued',

    CONSTRAINT fk_invoices_order
        FOREIGN KEY (order_id)
        REFERENCES orders(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT chk_invoices_status
        CHECK (status IN ('issued', 'paid', 'cancelled')),

    CONSTRAINT chk_invoices_due_date
        CHECK (due_date IS NULL OR due_date >= issued_at::DATE)
);


-- ИСТОРИЯ ИЗМЕНЕНИЯ СТАТУСОВ ЗАКАЗОВ
CREATE TABLE order_status_history (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id BIGINT NOT NULL,
    old_status VARCHAR(20),
    new_status VARCHAR(20) NOT NULL,
    changed_by BIGINT,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    comment TEXT,

    CONSTRAINT fk_status_history_order
        FOREIGN KEY (order_id)
        REFERENCES orders(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_status_history_employee
        FOREIGN KEY (changed_by)
        REFERENCES employees(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,

    CONSTRAINT chk_status_history_old_new
        CHECK (old_status IS NULL OR old_status <> new_status),

    CONSTRAINT chk_status_history_new_status
        CHECK (new_status IN (
            'new',
            'diagnostics',
            'in_progress',
            'ready',
            'closed',
            'cancelled'
        ))
);


-- Запрет пересечения активных заказов в одном рабочем боксе.
CREATE OR REPLACE FUNCTION check_bay_availability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.bay_id IS NULL OR NEW.status IN ('cancelled', 'closed') THEN
        RETURN NEW;
    END IF;
    PERFORM 1
    FROM work_bays
    WHERE id = NEW.bay_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Рабочий бокс с ID % не найден', NEW.bay_id;
    END IF;
    IF EXISTS (
        SELECT 1
        FROM orders o
        WHERE o.bay_id = NEW.bay_id
          AND o.id IS DISTINCT FROM NEW.id
          AND o.status NOT IN ('cancelled', 'closed')
          AND o.scheduled_start < NEW.scheduled_end
          AND NEW.scheduled_start < o.scheduled_end
    ) THEN
        RAISE EXCEPTION
            'Рабочий бокс % уже занят в указанный промежуток времени', NEW.bay_id
            USING ERRCODE = '23P01';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_check_bay_availability
BEFORE INSERT OR UPDATE OF bay_id, scheduled_start, scheduled_end, status
ON orders
FOR EACH ROW
EXECUTE FUNCTION check_bay_availability();

CREATE OR REPLACE FUNCTION adjust_part_stock(p_part_id BIGINT,p_delta INTEGER)
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE parts
    SET stock_qty = stock_qty + p_delta
    WHERE id = p_part_id
      AND stock_qty + p_delta >= 0;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Недостаточно запчастей на складе. ID запчасти: %', p_part_id;
    END IF;
END;
$$;


-- Триггерная функция для состава заказа
CREATE OR REPLACE FUNCTION trg_order_parts_stock()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    old_order_status VARCHAR(20);
    new_order_status VARCHAR(20);
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT status
        INTO new_order_status
        FROM orders
        WHERE id = NEW.order_id;
        IF new_order_status <> 'cancelled' THEN
            PERFORM adjust_part_stock(NEW.part_id, -NEW.quantity);
        END IF;

        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT status
        INTO old_order_status
        FROM orders
        WHERE id = OLD.order_id;
        IF COALESCE(old_order_status, 'new') <> 'cancelled' THEN
            PERFORM adjust_part_stock(OLD.part_id, OLD.quantity);
        END IF;
        RETURN OLD;
    ELSIF TG_OP = 'UPDATE' THEN
        SELECT status
        INTO old_order_status
        FROM orders
        WHERE id = OLD.order_id;
        SELECT status
        INTO new_order_status
        FROM orders
        WHERE id = NEW.order_id;

        IF COALESCE(old_order_status, 'new') <> 'cancelled' THEN
            PERFORM adjust_part_stock(OLD.part_id, OLD.quantity);
        END IF;

        IF new_order_status <> 'cancelled' THEN
            PERFORM adjust_part_stock(NEW.part_id, -NEW.quantity);
        END IF;

        RETURN NEW;
    END IF;

    RETURN NULL;
END;
$$;


CREATE TRIGGER trg_order_parts_stock
AFTER INSERT OR UPDATE OR DELETE
ON order_parts
FOR EACH ROW
EXECUTE FUNCTION trg_order_parts_stock();
CREATE OR REPLACE FUNCTION trg_order_status_stock()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE item RECORD;
BEGIN
    IF OLD.status <> 'cancelled'
       AND NEW.status = 'cancelled' THEN

        FOR item IN
            SELECT part_id, quantity
            FROM order_parts
            WHERE order_id = NEW.id
        LOOP
            PERFORM adjust_part_stock(item.part_id,item.quantity);
        END LOOP;

    ELSIF OLD.status = 'cancelled'
       AND NEW.status <> 'cancelled' THEN

        FOR item IN
            SELECT part_id, quantity
            FROM order_parts
            WHERE order_id = NEW.id
        LOOP
            PERFORM adjust_part_stock(item.part_id, -item.quantity);
        END LOOP;

    END IF;

    RETURN NEW;
END;
$$;


CREATE TRIGGER trg_order_status_stock
AFTER UPDATE OF status
ON orders
FOR EACH ROW
WHEN (OLD.status IS DISTINCT FROM NEW.status)
EXECUTE FUNCTION trg_order_status_stock();


-- контроль суммы платежей

CREATE OR REPLACE FUNCTION check_payment_total()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_order_id BIGINT;
    v_order_total NUMERIC(12, 2);
    v_paid_total NUMERIC(12, 2);
BEGIN
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    IF NEW.status <> 'paid' THEN
        RETURN NEW;
    END IF;
    SELECT id
    INTO v_order_id
    FROM orders
    WHERE id = NEW.order_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Заказ с ID % не найден', NEW.order_id;
    END IF;
    SELECT
        COALESCE((
            SELECT SUM(quantity * price_at_order)
            FROM order_services
            WHERE order_id = NEW.order_id
        ), 0)
        +
        COALESCE((
            SELECT SUM(quantity * price_at_order)
            FROM order_parts
            WHERE order_id = NEW.order_id
        ), 0)
    INTO v_order_total;
    SELECT COALESCE(SUM(amount), 0)
    INTO v_paid_total
    FROM payments
    WHERE order_id = NEW.order_id
      AND status = 'paid'
      AND id <> NEW.id;
    IF v_paid_total + NEW.amount > v_order_total THEN
        RAISE EXCEPTION
            'Сумма платежей (%) превышает стоимость заказа (%)',
            v_paid_total + NEW.amount,
            v_order_total;
    END IF;
    RETURN NEW;
END;
$$;


CREATE TRIGGER trg_check_payment_total
BEFORE INSERT OR UPDATE
ON payments
FOR EACH ROW
EXECUTE FUNCTION check_payment_total();





    
  
    END IF;

    -- Блокируем заказ, чтобы параллельные платежи
    -- не могли одновременно пройти проверку.
    SELECT id
    INTO v_order_id
    FROM orders
    WHERE id = NEW.order_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Заказ с ID % не найден', NEW.order_id;
    END IF;

    -- Рассчитываем стоимость услуг и запчастей.
    SELECT
        COALESCE((
            SELECT SUM(quantity * price_at_order)
            FROM order_services
            WHERE order_id = NEW.order_id
        ), 0)
        +
        COALESCE((
            SELECT SUM(quantity * price_at_order)
            FROM order_parts
            WHERE order_id = NEW.order_id
        ), 0)
    INTO v_order_total;

    -- Сумма уже оплаченных платежей.
    SELECT COALESCE(SUM(amount), 0)
    INTO v_paid_total
    FROM payments
    WHERE order_id = NEW.order_id
      AND status = 'paid'
      AND id <> NEW.id;

    IF v_paid_total + NEW.amount > v_order_total THEN
        RAISE EXCEPTION
            'Сумма платежей (%) превышает стоимость заказа (%)',
            v_paid_total + NEW.amount,
            v_order_total;
    END IF;

    RETURN NEW;
END;
$$;


CREATE TRIGGER trg_check_payment_total
BEFORE INSERT OR UPDATE
ON payments
FOR EACH ROW
EXECUTE FUNCTION check_payment_total();


-- Закрытие заказа после толко полной оплаты

CREATE OR REPLACE FUNCTION check_order_fully_paid()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_order_total NUMERIC(12, 2);
    v_paid_total NUMERIC(12, 2);
BEGIN
    IF NEW.status = 'closed' AND OLD.status IS DISTINCT FROM 'closed' THEN
        SELECT
            COALESCE((
                SELECT SUM(quantity * price_at_order)
                FROM order_services
                WHERE order_id = NEW.id
            ), 0)
            +
            COALESCE((
                SELECT SUM(quantity * price_at_order)
                FROM order_parts
                WHERE order_id = NEW.id
            ), 0)
        INTO v_order_total;
        SELECT COALESCE(SUM(amount), 0)
        INTO v_paid_total
        FROM payments
        WHERE order_id = NEW.id
          AND status = 'paid';
        IF v_paid_total < v_order_total THEN
            RAISE EXCEPTION
                'Нельзя закрыть заказ %: оплачено %, стоимость заказа %',
                NEW.id, v_paid_total, v_order_total;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_check_order_fully_paid
BEFORE UPDATE OF status
ON orders
FOR EACH ROW
EXECUTE FUNCTION check_order_fully_paid();

COMMIT;