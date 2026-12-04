from django.db import models
from django.conf import settings

from lots.models import Lot


class CartItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cart_items",
        db_column="user_id"
    )
    lot = models.ForeignKey(
        Lot,
        on_delete=models.CASCADE,
        related_name="in_carts",
        db_column="lot_id",
    )

    class Meta:
        db_table = "cart_items"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "lot"],
                name="unique_user_lot_in_cart",
            )
        ]

    def __str__(self):
        return f"Товар у кошику #{self.id}: користувач={self.user_id}, лот={self.lot_id}"
