from django.db import connection

from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from drf_spectacular.utils import extend_schema, inline_serializer, OpenApiParameter

from .permissions import IsEmployeeOrAdmin


def dynamic_row_field():
    return serializers.DictField(child=serializers.JSONField())

OrderFinancialResponseSerializer = inline_serializer(
    name="OrderFinancialResponse",
    fields={
        "order_id": serializers.IntegerField(),
        "car_id": serializers.IntegerField(required=False, allow_null=True),
        "client_id": serializers.IntegerField(required=False, allow_null=True),
        "client_name": serializers.CharField(required=False, allow_null=True),
        "brand": serializers.CharField(required=False, allow_null=True),
        "model": serializers.CharField(required=False, allow_null=True),
        "license_plate": serializers.CharField(required=False, allow_null=True),
        "order_status": serializers.CharField(required=False, allow_null=True),
        "order_total": serializers.DecimalField(max_digits=12, decimal_places=2, required=False),
        "services_total": serializers.DecimalField(max_digits=12, decimal_places=2, required=False),
        "parts_total": serializers.DecimalField(max_digits=12, decimal_places=2, required=False),
        "paid_total": serializers.DecimalField(max_digits=12, decimal_places=2, required=False),
        "balance_due": serializers.DecimalField(max_digits=12, decimal_places=2, required=False),
        "payment_status": serializers.CharField(required=False, allow_null=True),
    },
)

MechanicPerformanceRowSerializer = inline_serializer(
    name="MechanicPerformanceRow",
    fields={
        "mechanic_id": serializers.IntegerField(),
        "mechanic_name": serializers.CharField(),
        "mechanic_role": serializers.CharField(),
        "orders_count": serializers.IntegerField(),
        "service_revenue": serializers.DecimalField(max_digits=12, decimal_places=2),
        "revenue_rank": serializers.IntegerField(),
    },
)


OrderHistoryResponseSerializer = inline_serializer(
    name="OrderHistoryResponse",
    fields={
        "count": serializers.IntegerField(),
        "page": serializers.IntegerField(),
        "page_size": serializers.IntegerField(),
        "results": serializers.ListField(child=dynamic_row_field()),
    },
)

AnalyticsOverviewResponseSerializer = inline_serializer(
    name="AnalyticsOverviewResponse",
    fields={
        "clients": serializers.ListField(child=dynamic_row_field()),
        "categories": serializers.ListField(child=dynamic_row_field()),
        "orders": serializers.ListField(child=dynamic_row_field()),
        "daily": serializers.ListField(child=dynamic_row_field()),
        "abc_clients": serializers.ListField(child=dynamic_row_field()),
    },
)

RefreshAnalyticsResponseSerializer = inline_serializer(
    name="RefreshAnalyticsResponse",
    fields={"message": serializers.CharField()},
)

class OrderHistoryView(APIView):
    @extend_schema(
        summary="История заказов",
        description="История заказов с поиском, фильтрацией по статусу и пагинацией.",
        parameters=[
            OpenApiParameter(name="status", type=str, description="Статус заказа"),
            OpenApiParameter(name="search", type=str, description="Поиск по клиенту или автомобилю"),
            OpenApiParameter(name="page", type=int, description="Номер страницы"),
            OpenApiParameter(name="page_size", type=int, description="Количество записей на странице (до 100)"),
        ],
        responses={200: OrderHistoryResponseSerializer},
    )
    def get(self, request):
        status = request.query_params.get("status")
        search = request.query_params.get("search", "").strip()

        try:
            page = max(int(request.query_params.get("page", 1)), 1)
            page_size = min(
                max(int(request.query_params.get("page_size", 10)), 1),
                100,
            )
        except ValueError:
            raise ValidationError("Некорректные параметры пагинации.")

        conditions = []
        params = []

        if status:
            conditions.append("order_status = %s")
            params.append(status)

        if search:
            conditions.append("""
                (
                    client_name ILIKE %s
                    OR brand ILIKE %s
                    OR model ILIKE %s
                    OR license_plate ILIKE %s
                )
            """)
            value = f"%{search}%"
            params.extend([value] * 4)

        where = ""
        if conditions:
            where = "WHERE " + " AND ".join(conditions)

        offset = (page - 1) * page_size

        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*)
                FROM v_car_service_history
                {where}
                """,
                params,
            )
            total = cursor.fetchone()[0]

            cursor.execute(
                f"""
                SELECT *
                FROM v_car_service_history
                {where}
                ORDER BY
                    CASE
                        WHEN order_status = 'in_progress' THEN 0
                        WHEN order_status = 'new' THEN 1
                        WHEN order_status = 'diagnostics' THEN 2
                        WHEN order_status = 'waiting_parts' THEN 3
                        WHEN order_status = 'confirmed' THEN 4
                        WHEN order_status = 'accepted' THEN 5
                        WHEN order_status = 'ready' THEN 6
                        WHEN order_status = 'closed' THEN 7
                        WHEN order_status = 'cancelled' THEN 8
                        ELSE 9
                    END,
                    scheduled_start DESC NULLS LAST,
                    order_id DESC
                LIMIT %s OFFSET %s
                """,
                params + [page_size, offset],
            )

            columns = [column[0] for column in cursor.description]
            results = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

        return Response({
            "count": total,
            "page": page,
            "page_size": page_size,
            "results": results,
        })


class OrderFinancialView(APIView):
    @extend_schema(
        summary="Финансовая информация заказа",
        description="Возвращает суммы заказа, оплаты и задолженность.",
        responses={
            200: OrderFinancialResponseSerializer,
            404: inline_serializer(
                name="OrderFinancialNotFound",
                fields={"error": serializers.CharField()},
            ),
        },
    )
    def get(self, request, order_id):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT *
                FROM v_order_financial_summary
                WHERE order_id = %s
                """,
                [order_id],
            )

            row = cursor.fetchone()

            if row is None:
                return Response(
                    {"error": "Заказ не найден."},
                    status=404,
                )

            columns = [column[0] for column in cursor.description]

        return Response(dict(zip(columns, row)))


class AnalyticsOverviewView(APIView):
    @extend_schema(
        summary="Сводная аналитика",
        description="Отчёты по клиентам, категориям услуг, заказам, дневной выручке и ABC-сегментации.",
        responses={200: AnalyticsOverviewResponseSerializer},
    )
    def get(self, request):
        with connection.cursor() as cursor:

            cursor.execute("""
                SELECT
                    c.id AS client_id,
                    c.full_name,
                    c.phone,
                    COUNT(DISTINCT car.id) AS cars_count,
                    COUNT(DISTINCT ofs.order_id) AS orders_count,
                    COALESCE(SUM(ofs.order_total), 0)::NUMERIC(12, 2)
                        AS total_spent,
                    COALESCE(SUM(ofs.balance_due), 0)::NUMERIC(12, 2)
                        AS total_debt
                FROM clients c
                LEFT JOIN cars car ON car.client_id = c.id
                LEFT JOIN v_order_financial_summary ofs
                    ON ofs.car_id = car.id
                GROUP BY c.id, c.full_name, c.phone
                ORDER BY total_spent DESC, c.id
            """)
            columns = [column[0] for column in cursor.description]
            clients = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

            cursor.execute("""
                SELECT
                    s.category,
                    COUNT(os.id) AS positions_count,
                    SUM(os.quantity) AS total_units,
                    SUM(os.quantity * os.price_at_order)::NUMERIC(12, 2)
                        AS category_revenue
                FROM order_services os
                JOIN services s ON s.id = os.service_id
                JOIN orders o ON o.id = os.order_id
                WHERE o.status <> 'cancelled'
                GROUP BY s.category
                HAVING SUM(os.quantity * os.price_at_order) >= 2000.00
                ORDER BY category_revenue DESC
            """)
            columns = [column[0] for column in cursor.description]
            categories = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

            cursor.execute("""
                SELECT
                    ofs.order_id,
                    ofs.order_status,
                    ofs.order_total,
                    ROW_NUMBER() OVER (
                        ORDER BY ofs.order_total DESC, ofs.order_id
                    ) AS row_num,
                    RANK() OVER (
                        ORDER BY ofs.order_total DESC
                    ) AS cost_rank,
                    SUM(ofs.order_total) OVER (
                        ORDER BY ofs.order_id
                    ) AS cumulative_total,
                    CASE
                        WHEN SUM(ofs.order_total) OVER () > 0
                        THEN ROUND(
                            ofs.order_total /
                            SUM(ofs.order_total) OVER () * 100,
                            2
                        )
                        ELSE 0
                    END AS share_pct
                FROM v_order_financial_summary ofs
                WHERE ofs.order_status <> 'cancelled'
                ORDER BY cost_rank, ofs.order_id
            """)
            columns = [column[0] for column in cursor.description]
            orders = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
            cursor.execute("""
                WITH daily_orders AS (
                    SELECT
                        DATE(o.created_at) AS report_date,
                        COUNT(*) AS orders_created,
                        COALESCE(
                            SUM(ofs.order_total), 0
                        )::NUMERIC(12, 2) AS billed_amount
                    FROM orders o
                    JOIN v_order_financial_summary ofs
                        ON ofs.order_id = o.id
                    WHERE o.status <> 'cancelled'
                    GROUP BY DATE(o.created_at)
                ),
                daily_payments AS (
                    SELECT
                        DATE(COALESCE(paid_at, CURRENT_TIMESTAMP))
                            AS report_date,
                        COALESCE(SUM(amount), 0)::NUMERIC(12, 2)
                            AS collected_amount
                    FROM payments
                    WHERE status = 'paid'
                    GROUP BY DATE(COALESCE(paid_at, CURRENT_TIMESTAMP))
                ),
                combined_daily AS (
                    SELECT
                        COALESCE(
                            d.report_date, p.report_date
                        ) AS report_date,
                        COALESCE(d.orders_created, 0) AS orders_created,
                        COALESCE(d.billed_amount, 0)::NUMERIC(12, 2)
                            AS billed_amount,
                        COALESCE(p.collected_amount, 0)::NUMERIC(12, 2)
                            AS collected_amount
                    FROM daily_orders d
                    FULL OUTER JOIN daily_payments p
                        ON p.report_date = d.report_date
                )
                SELECT
                    report_date,
                    orders_created,
                    billed_amount,
                    collected_amount,
                    (billed_amount - collected_amount)::NUMERIC(12, 2)
                        AS day_gap,
                    LAG(billed_amount) OVER (
                        ORDER BY report_date
                    ) AS prev_day_billed,
                    (
                        billed_amount -
                        COALESCE(
                            LAG(billed_amount) OVER (
                                ORDER BY report_date
                            ), 0
                        )
                    )::NUMERIC(12, 2) AS delta_vs_prev_day,
                    SUM(collected_amount) OVER (
                        ORDER BY report_date
                    ) AS running_collected_total
                FROM combined_daily
                ORDER BY report_date
            """)
            columns = [column[0] for column in cursor.description]
            daily = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

            # 5. ABC-сегментация клиентов
            cursor.execute("""
                WITH client_metrics AS (
                    SELECT
                        c.id AS client_id,
                        c.full_name,
                        COUNT(DISTINCT ofs.order_id) AS orders_count,
                        COALESCE(
                            SUM(ofs.order_total), 0
                        )::NUMERIC(12, 2) AS total_billed,
                        COALESCE(
                            SUM(ofs.paid_total), 0
                        )::NUMERIC(12, 2) AS total_paid,
                        COALESCE(
                            SUM(ofs.balance_due), 0
                        )::NUMERIC(12, 2) AS total_due
                    FROM clients c
                    LEFT JOIN cars car ON car.client_id = c.id
                    LEFT JOIN v_order_financial_summary ofs
                        ON ofs.car_id = car.id
                        AND ofs.order_status <> 'cancelled'
                    GROUP BY c.id, c.full_name
                ),
                ranked_clients AS (
                    SELECT
                        *,
                        SUM(total_billed) OVER () AS grand_billed,
                        DENSE_RANK() OVER (
                            ORDER BY total_billed DESC
                        ) AS spend_rank
                    FROM client_metrics
                )
                SELECT
                    client_id,
                    full_name,
                    orders_count,
                    total_billed,
                    total_paid,
                    total_due,
                    spend_rank,
                    CASE
                        WHEN grand_billed = 0 THEN 'C'
                        WHEN total_billed / grand_billed >= 0.30 THEN 'A'
                        WHEN total_billed / grand_billed >= 0.10 THEN 'B'
                        ELSE 'C'
                    END AS client_segment
                FROM ranked_clients
                ORDER BY spend_rank, client_id
            """)
            columns = [column[0] for column in cursor.description]
            abc_clients = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

        return Response({
            "clients": clients,
            "categories": categories,
            "orders": orders,
            "daily": daily,
            "abc_clients": abc_clients,
        })


class MechanicPerformanceView(APIView):
    @extend_schema(
        summary="Эффективность механиков",
        description="Данные материализованного представления по выполненным работам и выручке.",
        responses={200: serializers.ListSerializer(child=MechanicPerformanceRowSerializer)},
    )
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    mechanic_id,
                    mechanic_name,
                    mechanic_role,
                    orders_count,
                    service_revenue,
                    revenue_rank
                FROM mv_mechanic_and_bay_performance
                ORDER BY revenue_rank, mechanic_name
            """)

            columns = [column[0] for column in cursor.description]
            results = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

        return Response(results)


class RefreshAnalyticsView(APIView):
    permission_classes = [IsEmployeeOrAdmin]

    @extend_schema(
        summary="Обновить аналитические данные",
        description="Обновляет материализованное представление аналитики.",
        request=None,
        responses={
            200: RefreshAnalyticsResponseSerializer,
            500: inline_serializer(
                name="RefreshAnalyticsError",
                fields={"error": serializers.CharField()},
            ),
        },
    )
    def post(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT public.fn_refresh_analytics_views()"
                )

            return Response({
                "message": "Аналитика успешно обновлена."
            })

        except Exception:
            return Response(
                {"error": "Не удалось обновить аналитику."},
                status=500,
            )