import logging

from django.db import DatabaseError, IntegrityError, OperationalError, connections
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("service.database")


def custom_exception_handler(exc, context):
    if isinstance(exc, DatabaseError):
        view = context.get("view")
        logger.error(
            "Ошибка базы данных при обработке API-запроса (view=%s): %s",
            view.__class__.__name__ if view else "unknown",
            exc,
            exc_info=(type(exc), exc, exc.__traceback__)
            if exc.__traceback__ is not None
            else False,
        )
        for connection in connections.all():
            if connection.in_atomic_block:
                connection.set_rollback(True)

        if isinstance(exc, IntegrityError):
            return Response(
                {"detail": "Операция нарушает ограничения целостности данных."},
                status=status.HTTP_409_CONFLICT,
            )
        if isinstance(exc, OperationalError):
            return Response(
                {"detail": "База данных временно недоступна. Повторите попытку позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {"detail": "Внутренняя ошибка базы данных."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    return drf_exception_handler(exc, context)
