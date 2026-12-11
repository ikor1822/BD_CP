from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import (
    Car,
    Employee,
    Order,
    OrderPart,
    OrderService,
    Part,
    Payment,
    Service,
    WorkshopSettings,
)


def order_completion_timestamp(order):
    scheduled_start = order.scheduled_start
    if timezone.is_naive(scheduled_start):
        scheduled_start = timezone.make_aware(
            scheduled_start,
            timezone.get_current_timezone(),
        )
    return max(timezone.now(), scheduled_start)


ACTIVE_ORDER_STATUSES = (
    "new",
    "confirmed",
    "accepted",
    "diagnostics",
    "waiting_parts",
    "in_progress",
    "ready",
)


@transaction.atomic
def create_order_with_items(
    *,
    car_id,
    scheduled_start,
    scheduled_end,
    services,
    parts,
    manager_id=None,
    problem_description="",
    booking_source="staff",
):
    if scheduled_end <= scheduled_start:
        raise ValueError("Время окончания должно быть позже времени начала.")

    car = Car.objects.select_for_update().get(pk=car_id)
    manager = None
    if manager_id is not None:
        manager = Employee.objects.select_for_update().get(pk=manager_id)

    if Order.objects.filter(
        car=car,
        status__in=ACTIVE_ORDER_STATUSES,
        scheduled_start__lt=scheduled_end,
        scheduled_end__gt=scheduled_start,
    ).exists():
        raise ValueError("У этого автомобиля уже есть запись на выбранное время.")

    settings_row = WorkshopSettings.objects.select_for_update().filter(pk=1).first()
    if settings_row is None:
        raise ValueError("Не найдены настройки автосервиса.")
    overlaps = Order.objects.filter(
        status__in=ACTIVE_ORDER_STATUSES,
        scheduled_start__lt=scheduled_end,
        scheduled_end__gt=scheduled_start,
    ).values_list("scheduled_start", "scheduled_end")
    events = []
    for left, right in overlaps:
        events.extend(
            ((max(left, scheduled_start), 1), (min(right, scheduled_end), -1))
        )
    events.extend(((scheduled_start, 1), (scheduled_end, -1)))
    events.sort(key=lambda event: (event[0], event[1]))
    current = peak = 0
    for _, delta in events:
        current += delta
        peak = max(peak, current)
    if peak > settings_row.max_cars:
        raise ValueError(
            f"Превышена вместимость автосервиса: максимум {settings_row.max_cars} автомобилей."
        )

    order = Order.objects.create(
        car=car,
        manager=manager,
        status="new",
        booking_source=booking_source,
        problem_description=problem_description,
        scheduled_start=scheduled_start,
        scheduled_end=scheduled_end,
        created_at=timezone.now(),
    )

    for item in services:
        service = Service.objects.get(pk=item["service_id"])
        quantity = int(item.get("quantity", 1))
        if quantity <= 0:
            raise ValueError("Количество услуги должно быть больше нуля.")
        OrderService.objects.create(
            order=order,
            service=service,
            quantity=quantity,
            price_at_order=service.base_price,
        )

    part_ids = sorted({int(item["part_id"]) for item in parts})
    locked_parts = {
        part.pk: part
        for part in Part.objects.select_for_update()
        .filter(pk__in=part_ids)
        .order_by("pk")
    }
    for item in parts:
        part_id = int(item["part_id"])
        quantity = int(item.get("quantity", 1))
        if quantity <= 0:
            raise ValueError("Количество запчасти должно быть больше нуля.")
        part = locked_parts.get(part_id)
        if part is None:
            raise ValueError(f"Запчасть с ID {part_id} не найдена.")
        if part.stock_qty < quantity:
            raise ValueError(
                f"Недостаточно запчасти «{part.name}»: доступно {part.stock_qty}, требуется {quantity}."
            )
        OrderPart.objects.create(
            order=order,
            part=part,
            quantity=quantity,
            price_at_order=part.sale_price,
        )
        part.stock_qty -= quantity

    return order


@transaction.atomic
def register_order_payment(*, order_id, amount, method, close_if_fully_paid=False):
    amount = Decimal(str(amount))
    if amount <= 0:
        raise ValueError("Сумма платежа должна быть больше нуля.")

    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == "cancelled":
        raise ValueError("Нельзя оплатить отменённый заказ.")
    if order.status == "closed":
        raise ValueError("Заказ уже закрыт.")

    services_total = sum(
        (
            row.price_at_order * row.quantity
            for row in OrderService.objects.filter(order=order)
        ),
        Decimal("0.00"),
    )
    parts_total = sum(
        (
            row.price_at_order * row.quantity
            for row in OrderPart.objects.filter(order=order)
        ),
        Decimal("0.00"),
    )
    paid_total = sum(
        (row.amount for row in Payment.objects.filter(order=order, status="paid")),
        Decimal("0.00"),
    )
    total = services_total + parts_total
    remaining = total - paid_total
    if amount > remaining:
        raise ValueError(
            f"Сумма платежа превышает задолженность. Остаток: {remaining:.2f}."
        )

    payment = Payment.objects.create(
        order=order,
        amount=amount,
        method=method,
        status="paid",
        paid_at=timezone.now(),
    )

    if close_if_fully_paid and paid_total + amount == total:
        if order.status != "ready":
            raise ValueError(
                "Полностью оплаченный заказ можно закрыть только после завершения ремонта."
            )
        order.status = "closed"
        order.completed_at = order_completion_timestamp(order)
        order.save(update_fields=["status", "completed_at"])
    return payment
