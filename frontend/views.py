
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import render, redirect
from django.utils import timezone

from service.models import Client
from service.permissions import (
    get_user_profile,
    is_employee_or_admin,
)

from .forms import RegistrationForm
from .models import UserProfile


def employee_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not is_employee_or_admin(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


def client_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        profile = get_user_profile(request.user)

        if (
            is_employee_or_admin(request.user)
            or not profile
            or profile.role != "client"
            or not profile.client_id
        ):
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapper


@login_required
def home(request):
    if is_employee_or_admin(request.user):
        return render(request, "frontend/home.html")

    profile = get_user_profile(request.user)

    if profile and profile.role == "client" and profile.client_id:
        return render(request, "frontend/client_home.html")

    raise PermissionDenied


@login_required
@employee_required
def orders(request):
    return render(request, "frontend/orders.html")


@login_required
@employee_required
def analytics(request):
    return render(request, "frontend/analytics.html")


@login_required
@employee_required
def clients(request):
    return render(request, "frontend/clients.html")


@login_required
@employee_required
def cars(request):
    return render(request, "frontend/cars.html")


@login_required
@employee_required
def services(request):
    return render(request, "frontend/services.html")


@login_required
@employee_required
def parts(request):
    return render(request, "frontend/parts.html")


@login_required
@employee_required
def payments(request):
    return render(request, "frontend/payments.html")


def register(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = RegistrationForm(request.POST)

        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save()

                    client = Client.objects.create(
                        full_name=form.cleaned_data["full_name"],
                        phone=form.cleaned_data["phone"],
                        email=form.cleaned_data["email"],
                        created_at=timezone.now(),
                    )

                    UserProfile.objects.create(
                        user=user,
                        role="client",
                        client=client,
                    )

                messages.success(
                    request,
                    "Регистрация прошла успешно. Теперь войдите в систему."
                )
                return redirect("login")

            except Exception:
                form.add_error(
                    None,
                    "Не удалось создать аккаунт. Попробуйте ещё раз."
                )
    else:
        form = RegistrationForm()

    return render(
        request,
        "frontend/register.html",
        {"form": form},
    )


@login_required
@client_required
def client_cars(request):
    return render(request, "frontend/client_cars.html")


@login_required
@client_required
def client_booking(request):
    return render(request, "frontend/client_booking.html")


@client_required
def client_orders(request):
    return render(request, "frontend/my_orders.html")