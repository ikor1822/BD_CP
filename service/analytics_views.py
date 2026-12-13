from django.db import connection
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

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
        "order_total": serializers.DecimalField(
            max_digits=12, decimal_places=2, required=False
        ),
        "services_total": serializers.DecimalField(
            max_digits=12, decimal_places=2, required=False
        ),
        "parts_total": serializers.DecimalField(
            max_digits=12, decimal_places=2, required=False
        ),
        "paid_total": serializers.DecimalField(
            max_digits=12, decimal_places=2, required=False
        ),
        "balance_due": serializers.DecimalField(
            max_digits=12, decimal_places=2, required=False
        ),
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
        "monthly_revenue": serializers.ListField(child=dynamic_row_field()),
        "unused_parts": serializers.ListField(child=dynamic_row_field()),
        "orders_with_debt": serializers.ListField(child=dynamic_row_field()),
        "parts_above_average": serializers.ListField(child=dynamic_row_field()),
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
            OpenApiParameter(
                name="search", type=str, description="Поиск по клиенту или автомобилю"
            ),
            OpenApiParameter(name="page", type=int, description="Номер страницы"),
            OpenApiParameter(
                name="page_size",
                type=int,
                description="Количество записей на странице (до 100)",
            ),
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
            results = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "results": results,
            }
        )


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
        description=(
            "Возвращает готовые аналитические отчёты из представлений PostgreSQL. "
            "Расчёты выполняются на стороне БД."
        ),
        responses={200: AnalyticsOverviewResponseSerializer},
    )
    def get(self, request):
        reports = {
            "clients": ("v_analytics_clients", "total_spent DESC, client_id"),
            "categories": ("v_analytics_service_categories", "category_revenue DESC"),
            "orders": ("v_analytics_order_ranking", "cost_rank, order_id"),
            "daily": ("v_analytics_daily_revenue", "report_date"),
            "abc_clients": ("v_analytics_abc_clients", "spend_rank, client_id"),
            "monthly_revenue": ("mv_monthly_revenue", "revenue_month"),
            "unused_parts": ("v_analytics_unused_parts", "id"),
            "orders_with_debt": ("v_analytics_orders_with_debt", "order_id"),
            "parts_above_average": ("v_analytics_parts_above_average", "id"),
        }

        result = {}
        with connection.cursor() as cursor:
            for key, (view_name, ordering) in reports.items():
                cursor.execute(f"SELECT * FROM {view_name} ORDER BY {ordering}")
                columns = [column[0] for column in cursor.description]
                result[key] = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return Response(result)


class MechanicPerformanceView(APIView):
    @extend_schema(
        summary="Эффективность механиков",
        description="Данные материализованного представления по выполненным работам и выручке.",
        responses={
            200: serializers.ListSerializer(child=MechanicPerformanceRowSerializer)
        },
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
            results = [dict(zip(columns, row)) for row in cursor.fetchall()]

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
                cursor.execute("SELECT public.fn_refresh_analytics_views()")

            return Response({"message": "Аналитика успешно обновлена."})

        except Exception:
            return Response(
                {"error": "Не удалось обновить аналитику."},
                status=500,
            )
