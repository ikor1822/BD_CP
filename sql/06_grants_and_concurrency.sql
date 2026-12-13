-- Дополнительные права прикладной роли.
-- Роль создаётся в roles.sh из DB_APP_USER; в .env.example это autoservice_app.

GRANT USAGE ON SCHEMA public TO autoservice_app;

-- Справочники и представления, используемые приложением.
GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLE public.car_models
TO autoservice_app;

GRANT SELECT
ON TABLE
    public.v_order_financial_summary,
    public.v_car_service_history,
    public.mv_mechanic_and_bay_performance
TO autoservice_app;

GRANT USAGE, SELECT
ON SEQUENCE public.car_models_id_seq
TO autoservice_app;

GRANT EXECUTE ON FUNCTION public.fn_calculate_order_total(BIGINT)
TO autoservice_app;

GRANT EXECUTE ON FUNCTION public.fn_refresh_analytics_views()
TO autoservice_app;

GRANT EXECUTE ON PROCEDURE public.proc_register_payment(BIGINT, NUMERIC, VARCHAR, BOOLEAN)
TO autoservice_app;
