from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("orders/", views.orders, name="orders"),
    path("analytics/", views.analytics, name="analytics"),
    path("clients/", views.clients, name="clients"),
    path("cars/", views.cars, name="cars"),
    path(
        "login/",
        LoginView.as_view(template_name="frontend/login.html"),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("services/", views.services, name="services"),
    path("parts/", views.parts, name="parts"),
    path("payments/", views.payments, name="payments"),
    path("register/", views.register, name="register"),
    path("my-cars/", views.client_cars, name="client-cars"),
    path("booking/", views.client_booking, name="client-booking"),
    path("my-orders/", views.client_orders, name="my-orders"),
]
