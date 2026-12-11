import sys
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone
from rest_framework.test import APITestCase

from frontend.models import UserProfile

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

    # Клиент может удалить собственный автомобиль, если по нему ещё нет заказов.
    def test_client_can_delete_own_car_without_orders(self):
        client_user = get_user_model().objects.create_user(
            username="car_owner", password="test-password"
        )
        UserProfile.objects.create(
            user=client_user, role="client", client=self.client_obj
        )
        self.client.force_authenticate(user=client_user)

        response = self.client.delete(f"/api/cars/{self.car.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Car.objects.filter(pk=self.car.id).exists())

    # Нельзя удалить собственный автомобиль, если на него уже оформлен заказ.
    def test_client_cannot_delete_car_with_orders(self):
        client_user = get_user_model().objects.create_user(
            username="car_owner_orders", password="test-password"
        )
        UserProfile.objects.create(
            user=client_user, role="client", client=self.client_obj
        )
        Order.objects.create(
            car=self.car,
            scheduled_start=self.start,
            scheduled_end=self.end,
            status="new",
            booking_source="website",
            created_at=timezone.now(),
        )
        self.client.force_authenticate(user=client_user)

        response = self.client.delete(f"/api/cars/{self.car.id}/")

        self.assertEqual(response.status_code, 409)
        self.assertTrue(Car.objects.filter(pk=self.car.id).exists())

    # Проверяем, что новая марка/модель автоматически добавляется в справочник при создании автомобиля.
    def test_car_creation_adds_missing_car_model_to_catalog(self):
        response = self.client.post(
            "/api/cars/",
            {
                "client": self.client_obj.id,
                "brand": "Mazda",
                "model": "CX-5",
                "vin": "JMZKE123456789012",
                "license_plate": "B222BB777",
                "year": 2022,
                "mileage": 12000,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["brand"], "Mazda")
        self.assertEqual(response.data["model"], "CX-5")
        self.assertTrue(CarModel.objects.filter(brand="Mazda", model="CX-5").exists())

    # Проверяем повторное использование существующей пары марки и модели без создания дубля.
    def test_car_creation_reuses_existing_car_model(self):
        response = self.client.post(
            "/api/cars/",
            {
                "client": self.client_obj.id,
                "brand": "Toyota",
                "model": "Camry",
                "vin": "JMZKE123456789013",
                "license_plate": "B333BB777",
                "year": 2021,
                "mileage": 15000,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            CarModel.objects.filter(brand="Toyota", model="Camry").count(), 1
        )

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

    # Проверяем, что заказ, услуги и запчасти создаются одной атомарной операцией, а остаток запчастей уменьшается.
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

    # Проверяем полный откат создания заказа, если запчастей на складе недостаточно.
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

    # Проверяем, что полная оплата и закрытие готового заказа выполняются вместе.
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

    # Проверяем, что платёж отменяется, если заказ нельзя закрыть.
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

    # Проверяем полный CRUD клиента: создание, чтение, изменение и удаление.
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

    # Проверяем, что клиента можно удалить вместе с автомобилем, если заказов нет.
    def test_client_delete_also_deletes_cars_without_orders(self):
        client = Client.objects.create(
            full_name="Клиент с автомобилем",
            phone="+79990000991",
            email="client-with-car@example.com",
            created_at=timezone.now(),
        )
        car = Car.objects.create(
            client=client,
            car_model=self.car_model,
            vin="XTA210990Y0000091",
            license_plate="A991AA777",
            year=2021,
            mileage=10000,
        )

        response = self.client.delete(f"/api/clients/{client.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Client.objects.filter(pk=client.pk).exists())
        self.assertFalse(Car.objects.filter(pk=car.pk).exists())

    # Проверяем, что клиент не удаляется, если хотя бы у одного его автомобиля есть заказ.
    def test_client_delete_is_rejected_when_car_has_orders(self):
        order = self.create_order()
        self.assertEqual(order.status_code, 201, order.data)

        response = self.client.delete(f"/api/clients/{self.client_obj.id}/")

        self.assertEqual(response.status_code, 409)
        self.assertIn("есть заказы", response.data["detail"])
        self.assertTrue(Client.objects.filter(pk=self.client_obj.pk).exists())
        self.assertTrue(Car.objects.filter(pk=self.car.pk).exists())
        self.assertTrue(Order.objects.filter(pk=order.data["id"]).exists())

    # Проверяем получение списка автомобилей через API.
    def test_car_list(self):
        response = self.client.get("/api/cars/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    # Проверяем создание клиентской записи на обслуживание через API.
    def test_create_booking(self):
        response = self.create_order()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "new")
        self.assertEqual(
            response.data["booking_source"],
            "website",
        )

    # Проверяем, что система запрещает пересекающиеся записи на один автомобиль.
    def test_overlapping_booking_is_rejected(self):
        first = self.create_order()
        self.assertEqual(first.status_code, 201)

        second = self.create_order(
            self.start + timedelta(hours=1),
            self.end + timedelta(hours=1),
        )

        self.assertEqual(second.status_code, 400)

        self.assertEqual(Order.objects.count(), 1)

    # Проверяем отклонение записи, у которой дата окончания раньше даты начала.
    def test_invalid_booking_interval(self):
        response = self.create_order(
            self.end,
            self.start,
        )

        self.assertEqual(response.status_code, 400)

    # Проверяем расчёт стоимости заказа с учётом услуг и запчастей.
    def test_calculate_order_cost(self):
        order_response = self.create_order()
        self.assertEqual(order_response.status_code, 201)

        order_id = order_response.data["id"]

        service_response = self.client.post(
            "/api/order-services/",
            {
                "order": order_id,
                "service": self.service.id,
                "quantity": 2,
            },
            format="json",
        )

        self.assertEqual(service_response.status_code, 201)

        part_response = self.client.post(
            "/api/order-parts/",
            {
                "order": order_id,
                "part": self.part.id,
                "quantity": 2,
            },
            format="json",
        )

        self.assertEqual(part_response.status_code, 201)

        response = self.client.get(f"/api/orders/{order_id}/cost/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            Decimal(str(response.data["services_total"])),
            Decimal("3000.00"),
        )
        self.assertEqual(
            Decimal(str(response.data["parts_total"])),
            Decimal("3600.00"),
        )
        self.assertEqual(
            Decimal(str(response.data["total"])),
            Decimal("6600.00"),
        )

        self.part.refresh_from_db()
        self.assertEqual(self.part.stock_qty, 18)

    # Проверяем фильтрацию заказов одновременно по статусу и клиенту.
    def test_order_filtering_by_status_and_client(self):
        order_response = self.create_order()
        self.assertEqual(order_response.status_code, 201)

        response = self.client.get(
            f"/api/orders/?status=new&client_id={self.client_obj.id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["id"],
            order_response.data["id"],
        )

    # Проверяем фильтрацию автомобилей по владельцу.
    def test_car_filtering_by_client(self):
        response = self.client.get(f"/api/cars/?client_id={self.client_obj.id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["id"],
            self.car.id,
        )

    # Проверяем поиск заказов и сортировку результатов.
    def test_order_search_and_sorting(self):
        later_start = self.start + timedelta(days=2)
        earlier_start = self.start

        later_order = self.create_order(
            later_start,
            later_start + timedelta(hours=2),
        )
        earlier_order = self.create_order(
            earlier_start,
            earlier_start + timedelta(hours=2),
        )

        self.assertEqual(later_order.status_code, 201)
        self.assertEqual(earlier_order.status_code, 201)

        response = self.client.get(
            "/api/orders/?search=Toyota&ordering=scheduled_start"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)

        results = response.data["results"]
        self.assertEqual(
            [item["id"] for item in results],
            [earlier_order.data["id"], later_order.data["id"]],
        )

    # Проверяем разбиение списка клиентов на страницы.
    def test_client_pagination(self):
        for index in range(3):
            Client.objects.create(
                full_name=f"Дополнительный клиент {index}",
                phone=f"+7999000010{index}",
                email=f"extra{index}@example.com",
                created_at=timezone.now(),
            )

        first_page = self.client.get("/api/clients/?page=1&page_size=2")

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(first_page.data["count"], 4)
        self.assertEqual(len(first_page.data["results"]), 2)
        self.assertIsNotNone(first_page.data["next"])

        second_page = self.client.get("/api/clients/?page=2&page_size=2")

        self.assertEqual(second_page.status_code, 200)
        self.assertEqual(len(second_page.data["results"]), 2)
        self.assertNotEqual(
            first_page.data["results"][0]["id"],
            second_page.data["results"][0]["id"],
        )

    # Проверяем доступность страниц документации API.
    def test_api_documentation_endpoints(self):
        schema_response = self.client.get("/api/schema/")
        swagger_response = self.client.get("/api/docs/")
        redoc_response = self.client.get("/api/redoc/")

        self.assertEqual(schema_response.status_code, 200)
        self.assertEqual(swagger_response.status_code, 200)
        self.assertEqual(redoc_response.status_code, 200)

    # Проверяем регистрацию оплаты и корректное закрытие полностью оплаченного заказа.
    def test_payment_and_order_closing(self):
        start = timezone.now() - timedelta(hours=3)
        end = timezone.now() - timedelta(hours=2)

        order_response = self.create_order(start, end)
        self.assertEqual(
            order_response.status_code,
            201,
            f"Ошибка создания заказа: {order_response.data}",
        )

        order_id = order_response.data["id"]
        service_response = self.client.post(
            "/api/order-services/",
            {
                "order": order_id,
                "service": self.service.id,
                "quantity": 1,
            },
            format="json",
        )

        self.assertEqual(service_response.status_code, 201)
        payment_response = self.client.post(
            "/api/payments/",
            {
                "order": order_id,
                "amount": "1500.00",
                "method": "card",
            },
            format="json",
        )

        self.assertEqual(
            payment_response.status_code,
            201,
            f"Ошибка оплаты: {payment_response.data}",
        )
        self.assertEqual(payment_response.data["status"], "paid")

        Order.objects.filter(pk=order_id).update(status="ready")

        close_response = self.client.post(
            f"/api/orders/{order_id}/close/",
            {},
            format="json",
        )

        self.assertEqual(
            close_response.status_code,
            200,
            f"Ошибка закрытия заказа: {close_response.data}",
        )
        self.assertEqual(close_response.data["status"], "closed")
        order = Order.objects.get(id=order_id)

        self.assertEqual(order.status, "closed")
        self.assertIsNotNone(order.completed_at)

    # Проверяем, что система не принимает оплату больше стоимости заказа.
    def test_overpayment_is_rejected(self):
        order_response = self.create_order()
        order_id = order_response.data["id"]

        self.client.post(
            "/api/order-services/",
            {
                "order": order_id,
                "service": self.service.id,
                "quantity": 1,
            },
            format="json",
        )

        response = self.client.post(
            "/api/payments/",
            {
                "order": order_id,
                "amount": "2000.00",
                "method": "card",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    # Проверяем запрет закрытия заказа, который ещё не оплачен полностью.
    def test_closing_unpaid_order_is_rejected(self):
        order_response = self.create_order()
        order_id = order_response.data["id"]

        self.client.post(
            "/api/order-services/",
            {
                "order": order_id,
                "service": self.service.id,
                "quantity": 1,
            },
            format="json",
        )

        response = self.client.post(
            f"/api/orders/{order_id}/close/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, "new")

    # Проверяем отклонение некорректного количества запчастей в заказе.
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

    # Проверяем, что при отмене заказа списанные запчасти возвращаются на склад.
    def test_cancel_order_restores_part_stock(self):
        order_response = self.create_order()
        self.assertEqual(order_response.status_code, 201)
        order_id = order_response.data["id"]

        part_response = self.client.post(
            "/api/order-parts/",
            {
                "order": order_id,
                "part": self.part.id,
                "quantity": 2,
            },
            format="json",
        )
        self.assertEqual(
            part_response.status_code,
            201,
            f"Ошибка добавления запчасти: {part_response.data}",
        )

        self.part.refresh_from_db()
        self.assertEqual(self.part.stock_qty, 18)

        cancel_response = self.client.post(
            f"/api/orders/{order_id}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(
            cancel_response.status_code,
            200,
            f"Ошибка отмены заказа: {cancel_response.data}",
        )
        self.assertEqual(cancel_response.data["status"], "cancelled")

        self.part.refresh_from_db()
        self.assertEqual(self.part.stock_qty, 20)

        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, "cancelled")

    # Проверяем, что один и тот же заказ нельзя отменить повторно.
    def test_repeated_order_cancellation_is_rejected(self):
        order_response = self.create_order()
        self.assertEqual(order_response.status_code, 201)
        order_id = order_response.data["id"]

        first_cancel = self.client.post(
            f"/api/orders/{order_id}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(first_cancel.status_code, 200)

        second_cancel = self.client.post(
            f"/api/orders/{order_id}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(second_cancel.status_code, 400)
        self.assertIn("Заказ уже отменён.", str(second_cancel.data))

    # Проверяем запрет отмены уже закрытого заказа.
    def test_closed_order_cancellation_is_rejected(self):
        start = timezone.now() - timedelta(hours=3)
        end = timezone.now() - timedelta(hours=2)

        order_response = self.create_order(start, end)
        self.assertEqual(order_response.status_code, 201)
        order_id = order_response.data["id"]

        service_response = self.client.post(
            "/api/order-services/",
            {
                "order": order_id,
                "service": self.service.id,
                "quantity": 1,
            },
            format="json",
        )
        self.assertEqual(service_response.status_code, 201)

        payment_response = self.client.post(
            "/api/payments/",
            {
                "order": order_id,
                "amount": "1500.00",
                "method": "card",
            },
            format="json",
        )
        self.assertEqual(
            payment_response.status_code,
            201,
            f"Ошибка оплаты: {payment_response.data}",
        )

        Order.objects.filter(pk=order_id).update(status="ready")

        close_response = self.client.post(
            f"/api/orders/{order_id}/close/",
            {},
            format="json",
        )
        self.assertEqual(
            close_response.status_code,
            200,
            f"Ошибка закрытия заказа: {close_response.data}",
        )

        cancel_response = self.client.post(
            f"/api/orders/{order_id}/cancel/",
            {},
            format="json",
        )
        self.assertEqual(cancel_response.status_code, 400)
        self.assertIn(
            "Нельзя отменить закрытый заказ.",
            str(cancel_response.data),
        )

        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, "closed")

    # Аналитические проверки на расширенном контрольном наборе данных.
    # Данные создаются непосредственно тестами, поэтому ожидаемые суммы известны заранее.
    # Аналитические проверки на расширенном контрольном наборе данных.
    # Данные создаются непосредственно тестами, поэтому ожидаемые суммы известны заранее.
    # Проверяем финансовую сводку заказа: суммы услуг, запчастей, итог и задолженность на контрольных данных.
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

    # Проверяем правильность расчёта количества услуг и выручки по категории на контрольном наборе заказов.
    def test_analytics_category_revenue_returns_known_result(self):
        quantities = list(range(1, 13))  # 12 заказов, от 1 до 12 услуг в каждом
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

    # Проверяем ранжирование заказов по стоимости и правильность присвоения мест.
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
        """Печатает сравнение контрольных и фактических значений в терминал."""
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
