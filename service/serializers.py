from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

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


class ClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = "__all__"
        read_only_fields = ("id", "created_at")

    def create(self, validated_data):
        validated_data["created_at"] = timezone.now()
        return super().create(validated_data)

    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        update_fields = list(validated_data.keys())
        if update_fields:
            instance.save(update_fields=update_fields)

        return instance


class CarSerializer(serializers.ModelSerializer):
    brand = serializers.CharField(write_only=True, required=False, max_length=100)
    model = serializers.CharField(write_only=True, required=False, max_length=100)
    car_model = serializers.PrimaryKeyRelatedField(
        queryset=CarModel.objects.all(), required=False
    )
    brand_name = serializers.CharField(source="car_model.brand", read_only=True)
    model_name = serializers.CharField(source="car_model.model", read_only=True)

    class Meta:
        model = Car
        fields = (
            "id",
            "client",
            "car_model",
            "brand",
            "model",
            "brand_name",
            "model_name",
            "vin",
            "license_plate",
            "year",
            "mileage",
        )
        read_only_fields = ("id",)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["brand"] = instance.car_model.brand
        data["model"] = instance.car_model.model
        return data

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            from .permissions import is_employee_or_admin

            if not is_employee_or_admin(request.user):
                fields["client"].read_only = True
        return fields

    def _resolve_model(self, validated_data):
        car_model = validated_data.pop("car_model", None)
        brand = validated_data.pop("brand", "").strip()
        model = validated_data.pop("model", "").strip()
        if car_model:
            if brand or model:
                raise serializers.ValidationError(
                    "Передайте car_model либо пару brand/model, но не оба варианта."
                )
            return car_model
        if not brand or not model:
            raise serializers.ValidationError(
                {
                    "model": "Укажите марку и модель автомобиля либо выберите запись из справочника."
                }
            )
        from django.db import IntegrityError, transaction

        try:
            with transaction.atomic():
                obj, _ = CarModel.objects.get_or_create(
                    brand__iexact=brand,
                    model__iexact=model,
                    defaults={"brand": brand, "model": model},
                )
                return obj
        except IntegrityError:
            return CarModel.objects.get(brand__iexact=brand, model__iexact=model)

    def create(self, validated_data):
        from django.db import transaction

        from .permissions import get_user_profile, is_employee_or_admin

        request = self.context.get("request")
        if request and not is_employee_or_admin(request.user):
            profile = get_user_profile(request.user)
            if not profile or not profile.client_id:
                raise serializers.ValidationError(
                    "У аккаунта не привязан профиль клиента."
                )
            validated_data["client"] = profile.client
        with transaction.atomic():
            validated_data["car_model"] = self._resolve_model(validated_data)
            return super().create(validated_data)

    def update(self, instance, validated_data):
        from django.db import transaction

        with transaction.atomic():
            if (
                "brand" in validated_data
                or "model" in validated_data
                or "car_model" in validated_data
            ):
                validated_data["car_model"] = self._resolve_model(validated_data)
            return super().update(instance, validated_data)


class OrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = "__all__"
        read_only_fields = (
            "id",
            "created_at",
            "status",
            "booking_source",
            "completed_at",
        )

    def validate(self, attrs):
        start = attrs.get(
            "scheduled_start", getattr(self.instance, "scheduled_start", None)
        )
        end = attrs.get("scheduled_end", getattr(self.instance, "scheduled_end", None))
        car = attrs.get("car", getattr(self.instance, "car", None))

        if start and end and end <= start:
            raise serializers.ValidationError(
                {"scheduled_end": "Время окончания должно быть позже времени начала."}
            )

        request = self.context.get("request")

        if request and request.user.is_authenticated:
            if not (request.user.is_superuser or request.user.is_staff):
                from frontend.models import UserProfile

                profile = UserProfile.objects.filter(user=request.user).first()

                if not profile:
                    raise serializers.ValidationError("Профиль пользователя не найден.")

                if profile.role == "client":
                    if not profile.client_id:
                        raise serializers.ValidationError(
                            "К аккаунту не привязан клиент."
                        )

                    if not car or car.client_id != profile.client_id:
                        raise serializers.ValidationError(
                            {"car": "Можно записать только свой автомобиль."}
                        )

                elif profile.role not in ("manager", "admin"):
                    raise serializers.ValidationError(
                        "Недостаточно прав для создания заказа."
                    )

        return attrs


class ServiceCatalogSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = "__all__"


class EmployeeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Employee
        fields = "__all__"


class OrderServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderService
        fields = "__all__"
        read_only_fields = ("id", "price_at_order")

    def validate(self, attrs):
        order = attrs.get("order")
        quantity = attrs.get("quantity")

        if quantity is not None and quantity <= 0:
            raise serializers.ValidationError(
                {"quantity": "Количество должно быть больше нуля."}
            )

        if order and order.status in ("closed", "cancelled"):
            raise serializers.ValidationError(
                "Нельзя добавлять услуги в закрытый или отменённый заказ."
            )

        return attrs

    def create(self, validated_data):
        service = validated_data["service"]
        validated_data["price_at_order"] = service.base_price
        return super().create(validated_data)


class OrderPartSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderPart
        fields = "__all__"
        read_only_fields = ("id", "price_at_order")

    def validate(self, attrs):
        order = attrs.get("order")
        quantity = attrs.get("quantity")

        if quantity is not None and quantity <= 0:
            raise serializers.ValidationError(
                {"quantity": "Количество должно быть больше нуля."}
            )

        if order and order.status in ("closed", "cancelled"):
            raise serializers.ValidationError(
                "Нельзя добавлять запчасти в закрытый или отменённый заказ."
            )

        part = attrs.get("part")
        if part is not None and quantity is not None and part.stock_qty < quantity:
            raise serializers.ValidationError(
                {
                    "quantity": f"На складе доступно {part.stock_qty} шт., запрошено {quantity}."
                }
            )

        return attrs

    def create(self, validated_data):
        part = validated_data["part"]
        validated_data["price_at_order"] = part.sale_price
        return super().create(validated_data)


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = "__all__"
        read_only_fields = ("id", "status", "paid_at")

    def validate(self, attrs):
        order = attrs.get("order")
        amount = attrs.get("amount")

        if amount is not None and amount <= 0:
            raise serializers.ValidationError(
                {"amount": "Сумма платежа должна быть больше нуля."}
            )

        if order and order.status in ("closed", "cancelled"):
            raise serializers.ValidationError(
                "Нельзя оплачивать закрытый или отменённый заказ."
            )
        if order and amount is not None:
            services_total = sum(
                (
                    x.price_at_order * x.quantity
                    for x in OrderService.objects.filter(order=order)
                ),
                Decimal("0.00"),
            )
            parts_total = sum(
                (
                    x.price_at_order * x.quantity
                    for x in OrderPart.objects.filter(order=order)
                ),
                Decimal("0.00"),
            )
            paid_total = sum(
                (x.amount for x in Payment.objects.filter(order=order, status="paid")),
                Decimal("0.00"),
            )
            if amount > services_total + parts_total - paid_total:
                raise serializers.ValidationError(
                    {"amount": "Сумма платежа превышает остаток задолженности."}
                )
        return attrs


class PartSerializer(serializers.ModelSerializer):
    class Meta:
        model = Part
        fields = "__all__"

    def validate(self, attrs):
        purchase_price = attrs.get(
            "purchase_price", getattr(self.instance, "purchase_price", None)
        )
        sale_price = attrs.get("sale_price", getattr(self.instance, "sale_price", None))
        stock_qty = attrs.get("stock_qty", getattr(self.instance, "stock_qty", None))
        min_stock_qty = attrs.get(
            "min_stock_qty", getattr(self.instance, "min_stock_qty", None)
        )

        if purchase_price is not None and purchase_price < 0:
            raise serializers.ValidationError(
                {"purchase_price": "Закупочная цена не может быть отрицательной."}
            )

        if sale_price is not None and sale_price < purchase_price:
            raise serializers.ValidationError(
                {"sale_price": "Продажная цена не может быть ниже закупочной."}
            )

        if stock_qty is not None and stock_qty < 0:
            raise serializers.ValidationError(
                {"stock_qty": "Количество не может быть отрицательным."}
            )

        if min_stock_qty is not None and min_stock_qty < 0:
            raise serializers.ValidationError(
                {"min_stock_qty": "Минимальный остаток не может быть отрицательным."}
            )

        return attrs


class BookingSerializer(serializers.Serializer):
    car = serializers.PrimaryKeyRelatedField(queryset=Car.objects.all())
    scheduled_start = serializers.DateTimeField()
    problem_description = serializers.CharField(
        required=False, allow_blank=True, max_length=2000
    )

    def validate(self, attrs):
        request = self.context["request"]
        from frontend.models import UserProfile

        profile = UserProfile.objects.filter(user=request.user, role="client").first()
        if not profile or not profile.client_id:
            raise serializers.ValidationError("Профиль клиента не найден.")
        if attrs["car"].client_id != profile.client_id:
            raise serializers.ValidationError(
                {"car": "Можно записать только свой автомобиль."}
            )
        if attrs["scheduled_start"] <= timezone.now():
            raise serializers.ValidationError(
                {"scheduled_start": "Выберите дату приезда в будущем."}
            )
        return attrs
