from django.db import models


class Client(models.Model):
    id = models.BigAutoField(primary_key=True)
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20, unique=True)
    email = models.CharField(max_length=254, unique=True)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "clients"

    def __str__(self):
        return self.full_name


class CarModel(models.Model):
    id = models.BigAutoField(primary_key=True)
    brand = models.CharField(max_length=100)
    model = models.CharField(max_length=100)

    class Meta:
        managed = False
        db_table = "car_models"
        ordering = ["brand", "model"]

    def __str__(self):
        return f"{self.brand} {self.model}"


class Car(models.Model):
    id = models.BigAutoField(primary_key=True)
    client = models.ForeignKey(Client, on_delete=models.DO_NOTHING, db_column="client_id", related_name="cars")
    car_model = models.ForeignKey(CarModel, on_delete=models.DO_NOTHING, db_column="model_id", related_name="cars")
    vin = models.CharField(max_length=17, unique=True)
    license_plate = models.CharField(max_length=15, unique=True)
    year = models.SmallIntegerField()
    mileage = models.IntegerField()

    class Meta:
        managed = False
        db_table = "cars"

    @property
    def brand(self):
        return self.car_model.brand

    @property
    def model(self):
        return self.car_model.model

    def __str__(self):
        return f"{self.car_model} ({self.license_plate})"


class Employee(models.Model):
    id = models.BigAutoField(primary_key=True)
    full_name = models.CharField(max_length=200)
    role = models.CharField(max_length=20)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2)
    hired_at = models.DateField()
    is_active = models.BooleanField()

    class Meta:
        managed = False
        db_table = "employees"

    def __str__(self):
        return self.full_name


class Service(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    base_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = "services"

    def __str__(self):
        return self.name


class Part(models.Model):
    id = models.BigAutoField(primary_key=True)
    sku = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    manufacturer = models.CharField(max_length=100)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2)
    sale_price = models.DecimalField(max_digits=10, decimal_places=2)
    stock_qty = models.IntegerField()
    min_stock_qty = models.IntegerField()

    class Meta:
        managed = False
        db_table = "parts"

    def __str__(self):
        return self.name


class Order(models.Model):
    STATUS_CHOICES = [
        ("new", "Новый"),
        ("confirmed", "Подтверждён"),
        ("accepted", "Принят"),
        ("diagnostics", "Диагностика"),
        ("waiting_parts", "Ожидание запчастей"),
        ("in_progress", "В работе"),
        ("ready", "Готов"),
        ("closed", "Закрыт"),
        ("cancelled", "Отменён"),
    ]

    id = models.BigAutoField(primary_key=True)
    car = models.ForeignKey(
        Car,
        on_delete=models.DO_NOTHING,
        db_column="car_id",
        related_name="orders",
    )
    manager = models.ForeignKey(
        Employee,
        on_delete=models.DO_NOTHING,
        db_column="manager_id",
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    booking_source = models.CharField(max_length=10)
    problem_description = models.TextField(null=True, blank=True)
    scheduled_start = models.DateTimeField()
    scheduled_end = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "orders"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Заказ №{self.id}"


class OrderService(models.Model):
    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(
        Order, on_delete=models.DO_NOTHING, db_column="order_id"
    )
    service = models.ForeignKey(
        Service, on_delete=models.DO_NOTHING, db_column="service_id"
    )
    mechanic = models.ForeignKey(
        Employee,
        on_delete=models.DO_NOTHING,
        db_column="mechanic_id",
        null=True,
        blank=True,
    )
    quantity = models.IntegerField()
    price_at_order = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = "order_services"


class OrderPart(models.Model):
    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(
        Order, on_delete=models.DO_NOTHING, db_column="order_id"
    )
    part = models.ForeignKey(
        Part, on_delete=models.DO_NOTHING, db_column="part_id"
    )
    quantity = models.IntegerField()
    price_at_order = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = "order_parts"


class Payment(models.Model):
    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(
        Order, on_delete=models.DO_NOTHING, db_column="order_id"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=20)
    status = models.CharField(max_length=20)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "payments"


class WorkshopSettings(models.Model):
    id = models.SmallIntegerField(primary_key=True)
    max_cars = models.IntegerField()
    default_stay_days = models.IntegerField()

    class Meta:
        managed = False
        db_table = "workshop_settings"
