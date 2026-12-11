from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import filters, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from frontend.models import UserProfile

from .business_transactions import (
    create_order_with_items,
    order_completion_timestamp,
    register_order_payment,
)
from .models import (
    Car,
    Client,
    Employee,
    Order,
    OrderPart,
    OrderService,
    Part,
    Payment,
    Service,
    WorkshopSettings,
)
from .permissions import (
    IsEmployeeOrAdmin,
    get_user_profile,
    is_employee_or_admin,
)
from .serializers import (
    BookingSerializer,
    CarSerializer,
    ClientSerializer,
    EmployeeSerializer,
    OrderPartSerializer,
    OrderSerializer,
    OrderServiceSerializer,
    PartSerializer,
    PaymentSerializer,
    ServiceCatalogSerializer,
)

BookingResponseSerializer = inline_serializer(
    name="BookingResponse",
    fields={
        "message": serializers.CharField(),
        "order_id": serializers.IntegerField(),
        "scheduled_end": serializers.DateTimeField(),
    },
)

MyOrderServiceSerializer = inline_serializer(
    name="MyOrderService",
    fields={
        "name": serializers.CharField(),
        "quantity": serializers.IntegerField(),
        "price": serializers.DecimalField(max_digits=12, decimal_places=2),
    },
)

MyOrderResponseSerializer = inline_serializer(
    name="MyOrderResponse",
    fields={
        "id": serializers.IntegerField(),
        "car": serializers.CharField(),
        "license_plate": serializers.CharField(),
        "scheduled_start": serializers.DateTimeField(),
        "scheduled_end": serializers.DateTimeField(),
        "status": serializers.CharField(),
        "services": serializers.ListSerializer(child=MyOrderServiceSerializer),
        "services_total": serializers.DecimalField(max_digits=12, decimal_places=2),
        "parts_total": serializers.DecimalField(max_digits=12, decimal_places=2),
        "total": serializers.DecimalField(max_digits=12, decimal_places=2),
        "paid_total": serializers.DecimalField(max_digits=12, decimal_places=2),
        "debt": serializers.DecimalField(max_digits=12, decimal_places=2),
    },
)


class StandardPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


def peak_occupancy(start, end, exclude_order_id=None):
    """Максимальное число одновременно занятых мест на заданном интервале."""
    active = [
        "new",
        "confirmed",
        "accepted",
        "diagnostics",
        "waiting_parts",
        "in_progress",
        "ready",
    ]
    qs = Order.objects.filter(
        status__in=active,
        scheduled_start__lt=end,
        scheduled_end__gt=start,
    )
    if exclude_order_id is not None:
        qs = qs.exclude(pk=exclude_order_id)
    events = []
    current_tz = timezone.get_current_timezone()
    for item_start, item_end in qs.values_list("scheduled_start", "scheduled_end"):
        # В SQL-схеме временные поля объявлены как TIMESTAMP WITHOUT TIME ZONE.
        # Поэтому PostgreSQL может вернуть naive datetime, тогда как DRF
        # разбирает дату из запроса в aware datetime (USE_TZ=True).
        # Приводим значения из БД к текущему часовому поясу перед сравнением.
        if timezone.is_naive(item_start):
            item_start = timezone.make_aware(item_start, current_tz)
        if timezone.is_naive(item_end):
            item_end = timezone.make_aware(item_end, current_tz)

        left = max(item_start, start)
        right = min(item_end, end)
        if left < right:
            events.append((left, 1))
            events.append((right, -1))
    # При совпадении времени сначала освобождаем место, затем занимаем его.
    events.sort(key=lambda event: (event[0], event[1]))
    current = maximum = 0
    for _, delta in events:
        current += delta
        maximum = max(maximum, current)
    return maximum


class ClientViewSet(viewsets.ModelViewSet):
    queryset = Client.objects.all()
    serializer_class = ClientSerializer
    pagination_class = StandardPagination
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["full_name", "phone", "email"]
    ordering_fields = ["id", "full_name", "created_at"]
    ordering = ["id"]

    def get_permissions(self):
        permissions = [IsAuthenticated()]

        if self.request.method not in SAFE_METHODS:
            permissions.append(IsEmployeeOrAdmin())

        return permissions

    def get_queryset(self):
        user = self.request.user

        if is_employee_or_admin(user):
            return Client.objects.all()

        profile = get_user_profile(user)

        if profile and profile.role == "client" and profile.client_id:
            return Client.objects.filter(pk=profile.client_id)

        return Client.objects.none()

    def destroy(self, request, *args, **kwargs):
        """Удаляет клиента вместе с автомобилями, если ни у одного нет заказов.

        Заказы, включая отменённые, блокируют удаление, чтобы не терять историю.
        Профиль пользователя сохраняется, но отвязывается от удаляемого клиента.
        """
        with transaction.atomic():
            client = get_object_or_404(
                Client.objects.select_for_update(),
                pk=self.get_object().pk,
            )
            cars = list(
                Car.objects.select_for_update()
                .filter(client_id=client.pk)
                .values_list("id", flat=True)
            )

            if cars and Order.objects.filter(car_id__in=cars).exists():
                return Response(
                    {
                        "detail": "Нельзя удалить клиента: у его автомобилей есть заказы."
                    },
                    status=409,
                )

            # Сохраняем учётную запись Django, отвязывая профиль от клиента.
            UserProfile.objects.filter(client_id=client.pk).update(client=None)

            # Сначала удаляем автомобили, затем клиента: FK cars.client_id имеет RESTRICT.
            if cars:
                Car.objects.filter(id__in=cars).delete()
            client.delete()

        return Response(status=204)


class CarViewSet(viewsets.ModelViewSet):
    queryset = Car.objects.select_related("client", "car_model").all()
    serializer_class = CarSerializer
    pagination_class = StandardPagination
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["car_model__brand", "car_model__model", "vin", "license_plate"]
    ordering_fields = ["id", "brand", "year", "mileage"]
    ordering = ["id"]

    def get_permissions(self):
        # Клиент может создавать, редактировать и удалять только собственные автомобили.
        # Доступ к конкретному объекту дополнительно ограничивается get_queryset().
        if self.request.method in ("POST", "PATCH", "DELETE"):
            return [IsAuthenticated()]

        if self.request.method not in SAFE_METHODS:
            return [IsAuthenticated(), IsEmployeeOrAdmin()]

        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        queryset = super().get_queryset()

        if is_employee_or_admin(user):
            client_id = self.request.query_params.get("client_id")
            if client_id:
                queryset = queryset.filter(client_id=client_id)
            return queryset

        profile = get_user_profile(user)

        if profile and profile.role == "client" and profile.client_id:
            return queryset.filter(client_id=profile.client_id)

        return queryset.none()

    def destroy(self, request, *args, **kwargs):
        car = self.get_object()
        # Любой заказ, включая отменённый, сохраняет ссылку на автомобиль.
        if Order.objects.filter(car_id=car.pk).exists():
            return Response(
                {"detail": "Нельзя удалить автомобиль: с ним связаны заказы."},
                status=409,
            )
        with transaction.atomic():
            car.delete()
        return Response(status=204)


class OrderViewSet(viewsets.ModelViewSet):
    queryset = Order.objects.select_related("car", "manager").all()
    serializer_class = OrderSerializer
    pagination_class = StandardPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = [
        "car__car_model__brand",
        "car__car_model__model",
        "car__license_plate",
    ]
    ordering_fields = [
        "id",
        "created_at",
        "scheduled_start",
        "status",
    ]
    ordering = ["-created_at"]

    def get_permissions(self):
        if self.action in ("list", "retrieve", "cost", "create", "cancel"):
            return [IsAuthenticated()]

        return [IsAuthenticated(), IsEmployeeOrAdmin()]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user

        if not is_employee_or_admin(user):
            profile = get_user_profile(user)

            if not profile or profile.role != "client" or not profile.client_id:
                return queryset.none()

            queryset = queryset.filter(car__client_id=profile.client_id)

        status = self.request.query_params.get("status")
        if status:
            queryset = queryset.filter(status=status)

        client_id = self.request.query_params.get("client_id")

        if is_employee_or_admin(user) and client_id:
            queryset = queryset.filter(car__client_id=client_id)

        return queryset

    @action(detail=False, methods=["post"], url_path="complete")
    def create_complete(self, request):
        """Создать заказ вместе с услугами и запчастями одной транзакцией."""
        data = request.data
        required = ("car", "scheduled_start", "scheduled_end")
        missing = [field for field in required if not data.get(field)]
        if missing:
            raise ValidationError({field: "Обязательное поле." for field in missing})
        try:
            order = create_order_with_items(
                car_id=int(data["car"]),
                scheduled_start=parse_datetime(data["scheduled_start"]),
                scheduled_end=parse_datetime(data["scheduled_end"]),
                services=data.get("services", []),
                parts=data.get("parts", []),
                manager_id=data.get("manager"),
                problem_description=data.get("problem_description", ""),
                booking_source="staff",
            )
        except (ValueError, TypeError, KeyError, ObjectDoesNotExist) as exc:
            raise ValidationError({"order": str(exc)}) from exc
        except DatabaseError as exc:
            raise ValidationError(
                {"order": "Не удалось оформить заказ. Все изменения отменены."}
            ) from exc
        return Response(
            OrderSerializer(order, context={"request": request}).data, status=201
        )

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                car = Car.objects.select_for_update().get(
                    pk=serializer.validated_data["car"].pk
                )
                start = serializer.validated_data["scheduled_start"]
                end = serializer.validated_data["scheduled_end"]
                if Order.objects.filter(
                    car=car,
                    status__in=[
                        "new",
                        "confirmed",
                        "accepted",
                        "diagnostics",
                        "waiting_parts",
                        "in_progress",
                        "ready",
                    ],
                    scheduled_start__lt=end,
                    scheduled_end__gt=start,
                ).exists():
                    raise ValidationError(
                        {
                            "booking": "У этого автомобиля уже есть запись на выбранное время."
                        }
                    )
                serializer.save(
                    status="new",
                    booking_source="website",
                    created_at=timezone.now(),
                )
        except ValidationError:
            raise
        except DatabaseError as exc:
            raise ValidationError(
                {
                    "booking": "Не удалось создать запись. Проверьте доступность машиномест и ограничения базы данных."
                }
            ) from exc

    @action(detail=True, methods=["get"])
    def cost(self, request, pk=None):
        order = self.get_object()

        services = OrderService.objects.filter(order=order)
        parts = OrderPart.objects.filter(order=order)

        services_total = sum(
            (item.price_at_order * item.quantity for item in services), Decimal("0.00")
        )

        parts_total = sum(
            (item.price_at_order * item.quantity for item in parts), Decimal("0.00")
        )

        return Response(
            {
                "order_id": order.id,
                "services_total": services_total,
                "parts_total": parts_total,
                "total": services_total + parts_total,
            }
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            with transaction.atomic():
                order = get_object_or_404(
                    self.filter_queryset(self.get_queryset()).select_for_update(), pk=pk
                )

                if not is_employee_or_admin(request.user):
                    if order.status != "new":
                        raise ValidationError(
                            "Клиент может отменить только новый заказ."
                        )
                elif order.status == "closed":
                    raise ValidationError("Нельзя отменить закрытый заказ.")

                if order.status == "cancelled":
                    raise ValidationError("Заказ уже отменён.")

                order.status = "cancelled"
                order.save(update_fields=["status"])

        except DatabaseError as exc:
            raise ValidationError(
                {
                    "order": (
                        "Не удалось отменить заказ. Проверьте ограничения базы данных."
                    )
                }
            ) from exc

        return Response(
            {
                "message": "Заказ успешно отменён.",
                "order_id": order.id,
                "status": order.status,
            }
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            with transaction.atomic():
                order = get_object_or_404(Order.objects.select_for_update(), pk=pk)

                if order.status == "closed":
                    raise ValidationError("Нельзя отменить закрытый заказ.")

                if order.status == "cancelled":
                    raise ValidationError("Заказ уже отменён.")

                order.status = "cancelled"
                order.save(update_fields=["status"])

        except DatabaseError as exc:
            raise ValidationError(
                {
                    "order": (
                        "Не удалось отменить заказ. Проверьте ограничения базы данных."
                    )
                }
            ) from exc

        return Response(
            {
                "message": "Заказ успешно отменён.",
                "order_id": order.id,
                "status": order.status,
            }
        )

    @action(detail=True, methods=["get"])
    def cost(self, request, pk=None):
        order = self.get_object()

        services = OrderService.objects.filter(order=order)
        parts = OrderPart.objects.filter(order=order)

        services_total = sum(
            (item.price_at_order * item.quantity for item in services), Decimal("0.00")
        )

        parts_total = sum(
            (item.price_at_order * item.quantity for item in parts), Decimal("0.00")
        )

        return Response(
            {
                "order_id": order.id,
                "services_total": services_total,
                "parts_total": parts_total,
                "total": services_total + parts_total,
            }
        )

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        try:
            with transaction.atomic():
                order = get_object_or_404(Order.objects.select_for_update(), pk=pk)

                if order.status != "ready":
                    raise ValidationError(
                        "Закрыть можно только заказ со статусом «Готов». Сначала завершите ремонт."
                    )

                total = sum(
                    (
                        x.price_at_order * x.quantity
                        for x in OrderService.objects.filter(order=order)
                    ),
                    Decimal("0.00"),
                )
                total += sum(
                    (
                        x.price_at_order * x.quantity
                        for x in OrderPart.objects.filter(order=order)
                    ),
                    Decimal("0.00"),
                )
                paid = sum(
                    (
                        x.amount
                        for x in Payment.objects.filter(order=order, status="paid")
                    ),
                    Decimal("0.00"),
                )
                if paid < total:
                    raise ValidationError(
                        f"Нельзя закрыть заказ: осталось оплатить {total - paid:.2f} руб."
                    )
                order.completed_at = order_completion_timestamp(order)
                order.status = "closed"
                order.save(update_fields=["status", "completed_at"])

        except DatabaseError as exc:
            raise ValidationError(
                {"order": f"Не удалось закрыть заказ: {exc}"}
            ) from exc

        return Response(
            {
                "message": "Заказ успешно закрыт.",
                "order_id": order.id,
                "status": order.status,
            }
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            with transaction.atomic():
                order = get_object_or_404(Order.objects.select_for_update(), pk=pk)

                if order.status == "closed":
                    raise ValidationError("Нельзя отменить закрытый заказ.")

                if order.status == "cancelled":
                    raise ValidationError("Заказ уже отменён.")

                order.status = "cancelled"
                order.save(update_fields=["status"])

        except DatabaseError as exc:
            raise ValidationError(
                {
                    "order": (
                        "Не удалось отменить заказ. Проверьте ограничения базы данных."
                    )
                }
            ) from exc

        return Response(
            {
                "message": "Заказ успешно отменён.",
                "order_id": order.id,
                "status": order.status,
            }
        )

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if not is_employee_or_admin(request.user):
            raise ValidationError("Отклонять записи может только сотрудник.")
        reason = str(request.data.get("reason", "")).strip()
        if len(reason) < 5:
            raise ValidationError(
                {"reason": "Укажите причину отклонения (не менее 5 символов)."}
            )
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
            if order.status != "new":
                raise ValidationError("Отклонить можно только новую заявку.")
            order.status = "cancelled"
            order.save(update_fields=["status"])
            # Триггер БД создаёт запись истории при смене статуса.
            from django.db import connection

            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE order_status_history SET comment = %s WHERE id = (SELECT id FROM order_status_history WHERE order_id = %s ORDER BY id DESC LIMIT 1)",
                    [f"Заявка отклонена. Причина: {reason}", order.id],
                )
        return Response(
            {
                "message": "Заявка отклонена.",
                "order_id": order.id,
                "status": order.status,
                "reason": reason,
            }
        )

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        if not is_employee_or_admin(request.user):
            raise ValidationError("Подтверждать записи может только сотрудник.")
        try:
            with transaction.atomic():
                settings_row = WorkshopSettings.objects.select_for_update().get(pk=1)
                order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
                if order.status != "new":
                    raise ValidationError("Подтвердить можно только новую запись.")
                end = request.data.get("scheduled_end") or order.scheduled_end
                from django.utils.dateparse import parse_datetime

                if isinstance(end, str):
                    end = parse_datetime(end)
                if not end or end <= order.scheduled_start:
                    raise ValidationError(
                        {"scheduled_end": "Дата выдачи должна быть позже даты приезда."}
                    )
                if (
                    peak_occupancy(
                        order.scheduled_start, end, exclude_order_id=order.pk
                    )
                    >= settings_row.max_cars
                ):
                    raise ValidationError(
                        f"На выбранный период нет свободного места. Вместимость автосервиса — {settings_row.max_cars} автомобилей."
                    )
                employee_id = getattr(
                    get_user_profile(request.user), "employee_id", None
                )
                order.manager_id = employee_id
                order.scheduled_end = end
                order.status = "confirmed"
                order.save(update_fields=["manager", "scheduled_end", "status"])
            return Response(
                {
                    "message": "Запись подтверждена.",
                    "order_id": order.id,
                    "status": order.status,
                }
            )
        except DatabaseError as exc:
            raise ValidationError(
                "Не удалось подтвердить запись из-за ограничения базы данных."
            ) from exc

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        if not is_employee_or_admin(request.user):
            raise ValidationError("Изменять этапы ремонта может только сотрудник.")
        transitions = {
            "confirmed": {"accepted"},
            "accepted": {"diagnostics"},
            "diagnostics": {"waiting_parts", "in_progress"},
            "waiting_parts": {"in_progress"},
            "in_progress": {"waiting_parts", "ready"},
            "ready": set(),
        }
        target = request.data.get("status")
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
            if target == "closed":
                raise ValidationError(
                    "Для закрытия используйте действие close после полной оплаты."
                )
            if target not in transitions.get(order.status, set()):
                raise ValidationError(
                    f"Недопустимый переход: {order.status} → {target}."
                )
            order.status = target
            order.save(update_fields=["status"])
        return Response(
            {
                "message": "Статус заказа обновлён.",
                "order_id": order.id,
                "status": order.status,
            }
        )


class ServiceCatalogViewSet(viewsets.ModelViewSet):
    queryset = Service.objects.all()
    serializer_class = ServiceCatalogSerializer
    pagination_class = StandardPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "category"]
    ordering_fields = ["id", "name", "category", "base_price"]
    ordering = ["id"]


class EmployeeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Employee.objects.filter(is_active=True)
    serializer_class = EmployeeSerializer


class PartViewSet(viewsets.ModelViewSet):
    queryset = Part.objects.all()
    serializer_class = PartSerializer
    pagination_class = StandardPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["sku", "name", "manufacturer"]
    ordering_fields = [
        "id",
        "name",
        "purchase_price",
        "sale_price",
        "stock_qty",
    ]
    ordering = ["id"]


class OrderServiceViewSet(viewsets.ModelViewSet):
    queryset = OrderService.objects.select_related("order", "service", "mechanic").all()
    serializer_class = OrderServiceSerializer

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsEmployeeOrAdmin()]

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                order = Order.objects.select_for_update().get(
                    pk=serializer.validated_data["order"].pk
                )
                if order.status in ("closed", "cancelled"):
                    raise ValidationError(
                        "Нельзя добавлять услуги в закрытый или отменённый заказ."
                    )
                service = serializer.validated_data["service"]
                serializer.save(price_at_order=service.base_price)
        except ValidationError:
            raise
        except DatabaseError as exc:
            raise ValidationError(
                {
                    "service": "Не удалось добавить услугу. Обновите карточку заказа и попробуйте снова."
                }
            ) from exc

    def perform_destroy(self, instance):
        if instance.order.status in ("closed", "cancelled"):
            raise ValidationError(
                "Нельзя удалять услуги из закрытого или отменённого заказа."
            )
        instance.delete()


class OrderPartViewSet(viewsets.ModelViewSet):
    queryset = OrderPart.objects.select_related("order", "part").all()
    serializer_class = OrderPartSerializer

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsEmployeeOrAdmin()]

    def get_queryset(self):
        queryset = super().get_queryset()
        status = self.request.query_params.get("status")
        search = self.request.query_params.get("search", "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if search.isdigit():
            queryset = queryset.filter(order_id=int(search))
        return queryset

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                order = Order.objects.select_for_update().get(
                    pk=serializer.validated_data["order"].pk
                )
                part = Part.objects.select_for_update().get(
                    pk=serializer.validated_data["part"].pk
                )
                quantity = serializer.validated_data["quantity"]
                if order.status in ("closed", "cancelled"):
                    raise ValidationError(
                        "Нельзя списывать запчасти в закрытый или отменённый заказ."
                    )
                if part.stock_qty < quantity:
                    raise ValidationError(
                        f"Недостаточно запчастей «{part.name}»: на складе {part.stock_qty}, требуется {quantity}."
                    )
                serializer.save(price_at_order=part.sale_price)
        except ValidationError:
            raise
        except DatabaseError as exc:
            raise ValidationError(
                {
                    "part": "Не удалось списать запчасть. Остаток мог измениться; обновите карточку заказа."
                }
            ) from exc


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.select_related("order").all()
    serializer_class = PaymentSerializer
    pagination_class = StandardPagination
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["id", "amount", "paid_at", "status"]
    ordering = ["-paid_at", "-id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        status = self.request.query_params.get("status")
        search = self.request.query_params.get("search", "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if search.isdigit():
            queryset = queryset.filter(order_id=int(search))
        return queryset

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsEmployeeOrAdmin()]

    def perform_create(self, serializer):
        data = serializer.validated_data
        try:
            payment = register_order_payment(
                order_id=data["order"].pk,
                amount=data["amount"],
                method=data["method"],
                close_if_fully_paid=bool(
                    self.request.data.get("close_if_fully_paid", False)
                ),
            )
            serializer.instance = payment
        except (ValueError, TypeError, ObjectDoesNotExist) as exc:
            raise ValidationError({"payment": str(exc)}) from exc
        except DatabaseError as exc:
            raise ValidationError(
                {"payment": "Не удалось провести оплату. Операция полностью отменена."}
            ) from exc


class ClientBookingView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Предварительная запись клиента",
        description="Клиент выбирает свой автомобиль, дату приезда и описывает проблему. Машиноместо резервируется на три дня с учётом общей вместимости автосервиса.",
        request=BookingSerializer,
        responses={201: BookingResponseSerializer},
    )
    def post(self, request):
        profile = get_user_profile(request.user)
        if not profile or profile.role != "client" or not profile.client_id:
            raise ValidationError("Профиль клиента не найден.")
        serializer = BookingSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                settings_row = WorkshopSettings.objects.select_for_update().get(pk=1)
                start = data["scheduled_start"]
                from datetime import timedelta

                end = start + timedelta(days=settings_row.default_stay_days)
                if peak_occupancy(start, end) >= settings_row.max_cars:
                    raise ValidationError(
                        {
                            "booking": f"На выбранный период нет свободных мест. Вместимость: {settings_row.max_cars} автомобилей."
                        }
                    )
                order = Order.objects.create(
                    car=data["car"],
                    manager=None,
                    status="new",
                    booking_source="website",
                    scheduled_start=start,
                    scheduled_end=end,
                    problem_description=data.get("problem_description", ""),
                    created_at=timezone.now(),
                )
            return Response(
                {
                    "message": "Предварительная запись создана. Место зарезервировано на три дня.",
                    "order_id": order.id,
                    "scheduled_end": order.scheduled_end,
                },
                status=201,
            )
        except DatabaseError as exc:
            raise ValidationError(
                {"booking": "Не удалось создать запись из-за ограничения базы данных."}
            ) from exc


class MyOrdersView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Мои заказы",
        description="Возвращает заказы авторизованного клиента с услугами и финансовой информацией.",
        responses={200: serializers.ListSerializer(child=MyOrderResponseSerializer)},
    )
    def get(self, request):
        profile = get_user_profile(request.user)

        if not profile or profile.role != "client" or not profile.client_id:
            raise ValidationError("Профиль клиента не найден.")

        orders = (
            Order.objects.filter(car__client_id=profile.client_id)
            .select_related("car")
            .order_by("-created_at")
        )

        result = []

        for order in orders:
            services = OrderService.objects.filter(order=order).select_related(
                "service"
            )

            parts = OrderPart.objects.filter(order=order).select_related("part")

            payments = Payment.objects.filter(order=order, status="paid")

            services_total = sum(
                (item.price_at_order * item.quantity for item in services),
                Decimal("0.00"),
            )

            parts_total = sum(
                (item.price_at_order * item.quantity for item in parts), Decimal("0.00")
            )

            paid_total = sum((payment.amount for payment in payments), Decimal("0.00"))

            result.append(
                {
                    "id": order.id,
                    "car": (f"{order.car.brand} {order.car.model}"),
                    "license_plate": order.car.license_plate,
                    "scheduled_start": order.scheduled_start,
                    "scheduled_end": order.scheduled_end,
                    "status": order.status,
                    "services": [
                        {
                            "name": item.service.name,
                            "quantity": item.quantity,
                            "price": item.price_at_order,
                        }
                        for item in services
                    ],
                    "services_total": services_total,
                    "parts_total": parts_total,
                    "total": services_total + parts_total,
                    "paid_total": paid_total,
                    "debt": services_total + parts_total - paid_total,
                }
            )

        paginator = StandardPagination()
        page = paginator.paginate_queryset(result, request, view=self)
        return paginator.get_paginated_response(page)
