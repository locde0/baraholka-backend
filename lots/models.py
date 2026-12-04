from django.db import models
from django.conf import settings

class Lot(models.Model):
    class Condition(models.TextChoices):
        NEW = "new", "Новий"
        USED = "used", "Вживаний"
        DAMAGED = "damaged", "Потребує ремонту"

    class Status(models.TextChoices):
        ACTIVE = "active", "Активний"
        RESERVED = "reserved", "Заброньовано"
        SOLD = "sold", "Продано"
        ARCHIVED = "archived", "В архіві"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lots",
        db_column="user_id"
    )

    price = models.DecimalField(max_digits=10, decimal_places=2)
    condition = models.CharField(
        max_length=20,
        choices=Condition.choices,
        default=Condition.USED
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )

    title = models.CharField(max_length=120)
    description = models.TextField()
    photos = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "lots"
        ordering = ["-id"]

    def __str__(self):
        return f"Лот #{self.id} ({self.price} грн) - {self.status}"
