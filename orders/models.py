from django.conf import settings
from django.db import models
from django.db.models import Q

from lots.models import Lot


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Очікує підтвердження"
        CONFIRMED = "confirmed", "Підтверджено"
        COMPLETED = "completed", "Завершено"
        CANCELLED = "cancelled", "Скасовано"

    OPEN_STATUSES = [Status.PENDING, Status.CONFIRMED]

    lot = models.ForeignKey(Lot, on_delete=models.PROTECT, related_name="orders")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchases")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "orders"
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["lot"],
                condition=Q(status__in=["pending", "confirmed"]),
                name="one_open_order_per_lot",
            )
        ]

    def __str__(self):
        return f"Замовлення #{self.id} на лот #{self.lot_id}"

    @property
    def seller(self):
        return self.lot.user
