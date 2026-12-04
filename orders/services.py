from django.db import transaction

from cart.models import CartItem
from lots.models import Lot
from orders.models import Order


class OrderError(Exception):
    pass


class OrderForbidden(OrderError):
    pass


def create_order(buyer, lot_id) -> Order:
    with transaction.atomic():
        lot = Lot.objects.select_for_update(of=("self",)).filter(pk=lot_id, user__is_active=True).first()
        if lot is None:
            raise OrderError("Лот не знайдено")
        if lot.user_id == buyer.id:
            raise OrderError("Не можна купити власний лот")
        if lot.status != Lot.Status.ACTIVE:
            raise OrderError("Лот уже заброньовано або продано")

        order = Order.objects.create(lot=lot, buyer=buyer, price=lot.price)
        lot.status = Lot.Status.RESERVED
        lot.save(update_fields=["status"])
        CartItem.objects.filter(user=buyer, lot=lot).delete()
    return order


def checkout(buyer):
    orders, failed = [], []
    for item in CartItem.objects.filter(user=buyer).order_by("id"):
        try:
            orders.append(create_order(buyer, item.lot_id))
        except OrderError as error:
            failed.append({"lot_id": item.lot_id, "detail": str(error)})
    return orders, failed


def _lock(order) -> Order:
    order = Order.objects.select_for_update().get(pk=order.pk)
    order.lot = Lot.objects.select_for_update().get(pk=order.lot_id)
    return order


def confirm_order(order, user) -> Order:
    with transaction.atomic():
        order = _lock(order)
        if order.lot.user_id != user.id:
            raise OrderForbidden("Підтвердити замовлення може лише продавець")
        if order.status != Order.Status.PENDING:
            raise OrderError("Підтвердити можна лише нове замовлення")

        order.status = Order.Status.CONFIRMED
        order.save(update_fields=["status", "updated_at"])
    return order


def complete_order(order, user) -> Order:
    with transaction.atomic():
        order = _lock(order)
        if order.buyer_id != user.id:
            raise OrderForbidden("Отримання підтверджує покупець")
        if order.status != Order.Status.CONFIRMED:
            raise OrderError("Завершити можна лише підтверджене замовлення")

        order.status = Order.Status.COMPLETED
        order.save(update_fields=["status", "updated_at"])
        order.lot.status = Lot.Status.SOLD
        order.lot.save(update_fields=["status"])
    return order


def cancel_order(order, user) -> Order:
    with transaction.atomic():
        order = _lock(order)
        if user.id not in (order.buyer_id, order.lot.user_id):
            raise OrderForbidden("Скасувати може лише покупець або продавець")
        if order.status not in Order.OPEN_STATUSES:
            raise OrderError("Замовлення вже закрите")

        order.status = Order.Status.CANCELLED
        order.cancelled_by = user
        order.save(update_fields=["status", "cancelled_by", "updated_at"])
        order.lot.status = Lot.Status.ACTIVE
        order.lot.save(update_fields=["status"])
    return order
