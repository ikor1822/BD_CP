import sys
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone
from rest_framework.test import APITestCase

from .business_transactions import create_order_with_items, register_order_payment
from .models import (
    Car,
    CarModel,
    Client,
    Employee,
    Order,
    OrderPart,
    OrderService,
    Part,
    Payment,
    Service,
)


class AutoserviceAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="test_employee",
            password="test-password",
            is_staff=True,
        )

        self.client.force_authenticate(user=self.user)

        self.client_obj = Client.objects.create(
            full_name="Тестовый Клиент",
            phone="+79990000001",
            email="test@example.com",
            created_at=timezone.now(),
        )
        self.car_model = CarModel.objects.create(brand="Toyota", model="Camry")
        self.car = Car.objects.create(
            client=self.client_obj,
            car_model=self.car_model,
            vin="XTA210990Y0000001",
            license_plate="A111AA777",
            year=2020,
            mileage=50000,
        )

        self.manager = Employee.objects.create(
            full_name="Тестовый Менеджер",
            role="manager",
            hourly_rate=1500,
            hired_at=timezone.now().date(),
            is_active=True,
        )

        self.service = Service.objects.create(
            name="Диагностика",
            category="Диагностика",
            base_price=1500,
        )

        self.part = Part.objects.create(
            sku="TEST-001",
            name="Тестовая запчасть",
            manufacturer="Test",
            purchase_price=1000,
            sale_price=1800,
            stock_qty=20,
            min_stock_qty=2,
        )

        self.start = timezone.now() + timedelta(days=10)
        self.end = self.start + timedelta(hours=2)

    def create_order(self, start=None, end=None):
        response = self.client.post(
            "/api/orders/",
            {
                "car": self.car.id,
                "scheduled_start": (start or self.start).isoformat(),
                "scheduled_end": (end or self.end).isoformat(),
            },
            format="json",
        )
        return response

    # Проверяет атомарное создание заказа, его услуг и запчастей со списанием остатков.
    def test_compound_order_creation_is_atomic(self):
        order = create_order_with_items(
            car_id=self.car.id,
            scheduled_start=self.start,
            scheduled_end=self.end,
            services=[{"service_id": self.service.id, "quantity": 2}],
            parts=[{"part_id": self.part.id, "quantity": 2}],
        )
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.assertEqual(OrderService.objects.filter(order=order).count(), 1)
        self.assertEqual(OrderPart.objects.filter(order=order).count(), 1)
        self.part.refresh_from_db()
        self.assertEqual(self.part.stock_qty, 18)

    # Проверяет полный откат создания заказа, если запчастей недостаточно.
    def test_compound_order_creation_rolls_back_everything(self):
        before_orders = Order.objects.count()
        before_stock = Part.objects.get(pk=self.part.pk).stock_qty
        with self.assertRaises(ValueError):
            create_order_with_items(
                car_id=self.car.id,
                scheduled_start=self.start,
                scheduled_end=self.end,
                services=[{"service_id": self.service.id, "quantity": 1}],
                parts=[{"part_id": self.part.id, "quantity": 999}],
            )
        self.assertEqual(Order.objects.count(), before_orders)
        self.assertEqual(OrderService.objects.count(), 0)
        self.assertEqual(OrderPart.objects.count(), 0)
        self.assertEqual(Part.objects.get(pk=self.part.pk).stock_qty, before_stock)

    # Проверяет успешную регистрацию полной оплаты и закрытие заказа одной транзакцией.
    def test_compound_payment_and_closing_are_atomic(self):
        order = create_order_with_items(
            car_id=self.car.id,
            scheduled_start=self.start,
            scheduled_end=self.end,
            services=[{"service_id": self.service.id, "quantity": 1}],
            parts=[],
        )
        order.status = "ready"
        order.save(update_fields=["status"])
        payment = register_order_payment(
            order_id=order.pk,
            amount=Decimal("1500.00"),
            method="card",
            close_if_fully_paid=True,
        )
        order.refresh_from_db()
        self.assertEqual(payment.status, "paid")
        self.assertEqual(order.status, "closed")

    # Проверяет, что при ошибке закрытия заказа платёж также откатывается.
    def test_payment_is_rolled_back_if_closing_fails(self):
        order = create_order_with_items(
            car_id=self.car.id,
            scheduled_start=self.start,
            scheduled_end=self.end,
            services=[{"service_id": self.service.id, "quantity": 1}],
            parts=[],
        )
        with self.assertRaises(ValueError):
            register_order_payment(
                order_id=order.pk,
                amount=Decimal("1500.00"),
                method="card",
                close_if_fully_paid=True,
            )
        self.assertEqual(Payment.objects.filter(order=order).count(), 0)
        order.refresh_from_db()
        self.assertEqual(order.status, "new")

    # Проверяет основные CRUD-операции с клиентом: создание, чтение, изменение и удаление.
    def test_client_crud(self):
        response = self.client.post(
            "/api/clients/",
            {
                "full_name": "Новый Клиент",
                "phone": "+79990000002",
                "email": "new@example.com",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        client_id = response.data["id"]

        response = self.client.get(f"/api/clients/{client_id}/")
        self.assertEqual(response.status_code, 200)

        response = self.client.patch(
            f"/api/clients/{client_id}/",
            {"full_name": "Изменённый Клиент"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["full_name"],
            "Изменённый Клиент",
        )

        response = self.client.delete(f"/api/clients/{client_id}/")
        self.assertEqual(response.status_code, 204)

    # Проверяет успешное создание клиентской записи через API.
    def test_create_booking(self):
        response = self.create_order()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "new")
        self.assertEqual(
            response.data["booking_source"],
            "website",
        )

    # Проверяет запрет двух пересекающихся записей на один автомобиль.
    def test_overlapping_booking_is_rejected(self):
        first = self.create_order()
        self.assertEqual(first.status_code, 201)

        second = self.create_order(
            self.start + timedelta(hours=1),
            self.end + timedelta(hours=1),
        )

        self.assertEqual(second.status_code, 400)

        self.assertEqual(Order.objects.count(), 1)

    # Проверяет отклонение записи с некорректным временным интервалом.
    def test_invalid_booking_interval(self):
        response = self.create_order(
            self.end,
            self.start,
        )

        self.assertEqual(response.status_code, 400)

    # Проверяет отказ при добавлении количества запчастей больше складского остатка.
    def test_invalid_part_quantity_is_rejected(self):
        order_response = self.create_order()
        order_id = order_response.data["id"]

        response = self.client.post(
            "/api/order-parts/",
            {
                "order": order_id,
                "part": self.part.id,
                "quantity": 100,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.part.refresh_from_db()
        self.assertEqual(self.part.stock_qty, 20)
        self.assertEqual(OrderPart.objects.count(), 0)

    # Проверяет финансовую сводку заказа на контрольных данных с заранее известными суммами.
    def test_analytics_financial_summary_returns_known_totals(self):
        order = create_order_with_items(
            car_id=self.car.id,
            scheduled_start=self.start,
            scheduled_end=self.end,
            services=[{"service_id": self.service.id, "quantity": 8}],
            parts=[{"part_id": self.part.id, "quantity": 4}],
        )

        response = self.client.get(f"/api/order-financial/{order.id}/")
        self.assertEqual(response.status_code, 200)
        actual = {
            "Количество услуг": int(
                OrderService.objects.filter(order=order).aggregate(
                    total=Sum("quantity")
                )["total"]
            ),
            "Количество запчастей": int(
                OrderPart.objects.filter(order=order).aggregate(total=Sum("quantity"))[
                    "total"
                ]
            ),
            "Услуги": Decimal(str(response.data["services_total"])),
            "Запчасти": Decimal(str(response.data["parts_total"])),
            "Итого": Decimal(str(response.data["order_total"])),
            "Оплачено": Decimal(str(response.data["paid_total"])),
            "Долг": Decimal(str(response.data["balance_due"])),
            "Статус оплаты": response.data["payment_status"],
        }
        expected = {
            "Количество услуг": 8,
            "Количество запчастей": 4,
            "Услуги": Decimal("12000.00"),
            "Запчасти": Decimal("7200.00"),
            "Итого": Decimal("19200.00"),
            "Оплачено": Decimal("0.00"),
            "Долг": Decimal("19200.00"),
            "Статус оплаты": "unpaid",
        }
        for field, expected_value in expected.items():
            self.assertEqual(
                actual[field],
                expected_value,
                f"Финансовая сводка: {field}; ожидалось {expected_value}, получено {actual[field]}",
            )
        self._show_analytics_result(
            "1. Финансовая сводка (12 единиц в заказе)", expected, actual
        )

    # Проверяет расчёт количества услуг и выручки по категории на контрольных данных.
    def test_analytics_category_revenue_returns_known_result(self):
        quantities = list(range(1, 13))
        for index, quantity in enumerate(quantities):
            start = self.start + timedelta(days=index)
            create_order_with_items(
                car_id=self.car.id,
                scheduled_start=start,
                scheduled_end=start + timedelta(hours=2),
                services=[{"service_id": self.service.id, "quantity": quantity}],
                parts=[],
            )

        response = self.client.get("/api/analytics/overview/")
        self.assertEqual(response.status_code, 200)
        category = next(
            row
            for row in response.data["categories"]
            if row["category"] == self.service.category
        )
        actual = {
            "Количество заказов с услугой": OrderService.objects.filter(
                service=self.service
            )
            .values("order_id")
            .distinct()
            .count(),
            "Позиции услуг": category["positions_count"],
            "Количество услуг": category["total_units"],
            "Выручка": Decimal(str(category["category_revenue"])),
        }
        expected = {
            "Количество заказов с услугой": 12,
            "Позиции услуг": 12,
            "Количество услуг": 78,
            "Выручка": Decimal("117000.00"),
        }
        for field, expected_value in expected.items():
            self.assertEqual(
                actual[field],
                expected_value,
                f"Выручка категории: {field}; ожидалось {expected_value}, получено {actual[field]}",
            )
        self._show_analytics_result(
            "2. Выручка категории (12 заказов)", expected, actual
        )

    # Проверяет правильность ранжирования заказов по общей стоимости.
    def test_analytics_order_ranking_returns_known_result(self):
        created_orders = []
        for quantity in range(1, 11):
            start = self.start + timedelta(days=quantity - 1)
            order = create_order_with_items(
                car_id=self.car.id,
                scheduled_start=start,
                scheduled_end=start + timedelta(hours=2),
                services=[{"service_id": self.service.id, "quantity": quantity}],
                parts=[],
            )
            created_orders.append((quantity, order))

        response = self.client.get("/api/analytics/overview/")
        self.assertEqual(response.status_code, 200)
        ranked = response.data["orders"]
        actual_rows = []
        expected_rows = []
        for quantity, order in reversed(created_orders):
            row = next(item for item in ranked if item["order_id"] == order.id)
            actual_rows.append((Decimal(str(row["order_total"])), row["cost_rank"]))
            expected_rows.append((Decimal(str(1500 * quantity)), 11 - quantity))

        self.assertEqual(
            actual_rows,
            expected_rows,
            f"Ранжирование 10 заказов: ожидалось {expected_rows}, получено {actual_rows}",
        )
        expected = {
            f"Заказ с {quantity} услугами": expected_rows[index]
            for index, quantity in enumerate(range(10, 0, -1))
        }
        actual = {
            f"Заказ с {quantity} услугами": actual_rows[index]
            for index, quantity in enumerate(range(10, 0, -1))
        }
        self._show_analytics_result("3. Ранжирование 10 заказов", expected, actual)

    def _show_analytics_result(self, title, expected, actual):
        lines = [
            f"\n[АНАЛИТИКА] {title}",
            "Показатель | Ожидалось | Получено | Результат",
        ]
        for field, expected_value in expected.items():
            actual_value = actual[field]
            lines.append(
                f"{field} | {expected_value} | {actual_value} | "
                f"{'OK' if actual_value == expected_value else 'ОШИБКА'}"
            )
        sys.__stdout__.write("\n".join(lines) + "\n")
        sys.__stdout__.flush()

#Проверяет безопасное преобразование ошибок PostgreSQL в HTTP-ответы.
class DatabaseExceptionHandlerTests(APITestCase):

    def _handle(self, exception):
        from rest_framework.test import APIRequestFactory
        from .api_exceptions import custom_exception_handler

        request = APIRequestFactory().get("/api/test/")
        return custom_exception_handler(exception, {"request": request, "view": None})

    def test_integrity_error_returns_conflict_without_database_details(self):
        from django.db import IntegrityError

        response = self._handle(IntegrityError("duplicate key value violates constraint secret_name"))
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("secret_name", str(response.data))
        self.assertNotIn("duplicate key", str(response.data))

    def test_operational_error_returns_service_unavailable(self):
        from django.db import OperationalError

        response = self._handle(OperationalError("connection refused"))
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("connection refused", str(response.data))

    def test_other_database_error_returns_internal_server_error(self):
        from django.db import DatabaseError

        response = self._handle(DatabaseError("internal SQL details"))
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("internal SQL details", str(response.data))
