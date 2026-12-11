from django.core.exceptions import ObjectDoesNotExist
from rest_framework.permissions import BasePermission


def get_user_profile(user):
    try:
        return user.userprofile
    except ObjectDoesNotExist:
        return None


def is_employee_or_admin(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    profile = get_user_profile(user)
    return profile is not None and profile.role in ("manager", "admin")


class IsEmployeeOrAdmin(BasePermission):
    message = "Недостаточно прав для выполнения операции."

    def has_permission(self, request, view):
        return is_employee_or_admin(request.user)
