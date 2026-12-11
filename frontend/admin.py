from decimal import Decimal

from django import forms
from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from service.models import Employee

from .models import UserProfile


class UserProfileAdminForm(forms.ModelForm):
    employee_full_name = forms.CharField(
        label="ФИО сотрудника",
        required=False,
        max_length=200,
    )
    employee_hourly_rate = forms.DecimalField(
        label="Ставка сотрудника (руб./час)",
        required=False,
        min_value=Decimal("0.01"),
        initial=Decimal("1000.00"),
        max_digits=10,
        decimal_places=2,
    )
    employee_hired_at = forms.DateField(
        label="Дата приёма на работу",
        required=False,
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    employee_is_active = forms.BooleanField(
        label="Сотрудник активен",
        required=False,
        initial=True,
    )

    class Meta:
        model = UserProfile
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("role") == "manager" and not cleaned_data.get("employee"):
            user = cleaned_data.get("user")
            full_name = cleaned_data.get("employee_full_name")
            if not full_name and user:
                full_name = user.get_full_name() or user.username
            if not full_name:
                self.add_error("employee_full_name", "Укажите ФИО сотрудника.")
            else:
                cleaned_data["employee_full_name"] = full_name
            if not cleaned_data.get("employee_hourly_rate"):
                self.add_error("employee_hourly_rate", "Укажите ставку сотрудника.")
        return cleaned_data


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    form = UserProfileAdminForm
    list_display = ("user", "role", "client", "employee")
    list_filter = ("role",)
    search_fields = (
        "user__username",
        "user__email",
        "client__full_name",
        "employee__full_name",
    )
    fields = (
        "user",
        "role",
        "client",
        "employee",
        "employee_full_name",
        "employee_hourly_rate",
        "employee_hired_at",
        "employee_is_active",
    )

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if obj.role == "manager":
            obj.client = None
            employee = obj.employee
            if employee is None:
                employee = Employee.objects.create(
                    full_name=form.cleaned_data["employee_full_name"],
                    role="manager",
                    hourly_rate=form.cleaned_data.get("employee_hourly_rate")
                    or Decimal("1000.00"),
                    hired_at=form.cleaned_data.get("employee_hired_at")
                    or timezone.localdate(),
                    is_active=form.cleaned_data.get("employee_is_active", True),
                )
            else:
                employee.role = "manager"
                employee.save(update_fields=["role"])
            obj.employee = employee
        else:
            # Убираем связь с профилем, но саму запись в employees не удаляем.
            obj.employee = None

        super().save_model(request, obj, form, change)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("full_name", "role", "hourly_rate", "hired_at", "is_active")
    list_filter = ("role", "is_active")
    search_fields = ("full_name",)
