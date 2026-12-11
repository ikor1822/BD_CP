-- Подставь реальное имя роли приложения из init-скрипта, если оно отличается от app_user
GRANT USAGE ON SCHEMA public TO app_user;
GRANT SELECT ON v_order_financial_summary, v_car_service_history, mv_mechanic_and_bay_performance TO app_user;
GRANT EXECUTE ON FUNCTION fn_calculate_order_total(BIGINT) TO app_user;
GRANT EXECUTE ON FUNCTION fn_refresh_analytics_views() TO app_user;
GRANT EXECUTE ON PROCEDURE proc_register_payment(BIGINT, NUMERIC, VARCHAR, BOOLEAN) TO app_user;