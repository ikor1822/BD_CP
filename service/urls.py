
from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ClientViewSet,
    CarViewSet,
    OrderViewSet,
    ServiceCatalogViewSet,
    EmployeeViewSet,
    PartViewSet,
    OrderServiceViewSet,
    OrderPartViewSet,
    PaymentViewSet,
    ClientBookingView,
    MyOrdersView,
)

from .analytics_views import (
    OrderHistoryView,
    OrderFinancialView,
    AnalyticsOverviewView,
    MechanicPerformanceView,
    RefreshAnalyticsView,
)

router = DefaultRouter()

router.register("clients", ClientViewSet)
router.register("cars", CarViewSet)
router.register("orders", OrderViewSet)
router.register("services", ServiceCatalogViewSet)
router.register("employees", EmployeeViewSet)
router.register("parts", PartViewSet)
router.register("order-services", OrderServiceViewSet)
router.register("order-parts", OrderPartViewSet)
router.register("payments", PaymentViewSet)

urlpatterns = [
    path("my-orders/", MyOrdersView.as_view(), name="api-my-orders"),
    path("order-history/", OrderHistoryView.as_view(), name="order-history"),
    path("order-financial/<int:order_id>/", OrderFinancialView.as_view(), name="order-financial"),
    path("analytics/overview/", AnalyticsOverviewView.as_view(), name="analytics-overview"),
    path("analytics/mechanics/", MechanicPerformanceView.as_view(),name="mechanic-performance"),
    path("analytics/refresh/", RefreshAnalyticsView.as_view(),name="analytics-refresh"),
    path("orders/booking/", ClientBookingView.as_view(), name="api-client-booking"),
] + router.urls
