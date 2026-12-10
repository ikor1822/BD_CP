from django.conf import settings
from django.db import models

from service.models import Client, Employee


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ("client", "Клиент"),
        ("manager", "Менеджер"),
        ("admin", "Администратор"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
    )
    role = models.CharField(
        max_length=10,
        choices=ROLE_CHOICES,
        default="client",
    )
    client = models.OneToOneField(
        Client,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    employee = models.OneToOneField(
        Employee,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )

    def __str__(self):
        return f"{self.user.username} — {self.get_role_display()}"
