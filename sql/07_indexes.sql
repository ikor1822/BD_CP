CREATE INDEX IF NOT EXISTS idx_orders_car_created_at
    ON orders (car_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_payments_paid_at_order
    ON payments (paid_at, order_id)
    INCLUDE (amount);

CREATE INDEX IF NOT EXISTS idx_orders_active_created_at
    ON orders (created_at DESC)
    WHERE status IN ('new', 'diagnostics', 'in_progress', 'ready');

ANALYZE orders;
ANALYZE payments;

