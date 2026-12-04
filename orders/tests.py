from decimal import Decimal

from django.db import IntegrityError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from cart.models import CartItem
from lots.models import Lot
from orders.models import Order
from users.models import User


class OrderTests(APITestCase):
    list_url = reverse("order-list")
    checkout_url = reverse("order-checkout")

    def setUp(self):
        self.seller = User.objects.create_user(email="seller@ukma.edu.ua", phone="+380501112233", discord="seller")
        self.buyer = User.objects.create_user(email="buyer@ukma.edu.ua", discord="buyer")
        self.stranger = User.objects.create_user(email="stranger@ukma.edu.ua")
        self.lot = self.make_lot("Лампа", "150.00")

    def make_lot(self, title, price, **extra):
        return Lot.objects.create(user=self.seller, title=title, price=Decimal(price), description="x", **extra)

    def buy(self, user=None, lot=None):
        self.client.force_authenticate(user or self.buyer)
        return self.client.post(self.list_url, {"lot_id": (lot or self.lot).id}, format="json")

    def act(self, user, order_id, name):
        self.client.force_authenticate(user)
        return self.client.post(reverse(f"order-{name}", args=[order_id]))

    def refresh_lot(self):
        self.lot.refresh_from_db()
        return self.lot.status

    def test_buying_reserves_lot_and_fixes_price(self):
        response = self.buy()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(response.data["price"], "150.00")
        self.assertEqual(response.data["seller"]["id"], self.seller.id)
        self.assertEqual(self.refresh_lot(), Lot.Status.RESERVED)

    def test_lot_cannot_be_bought_twice(self):
        self.buy()
        second = self.buy(user=self.stranger)

        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), 1)

    def test_database_allows_one_open_order_per_lot(self):
        Order.objects.create(lot=self.lot, buyer=self.buyer, price=self.lot.price)

        with self.assertRaises(IntegrityError):
            Order.objects.create(lot=self.lot, buyer=self.stranger, price=self.lot.price)

    def test_cannot_buy_own_archived_or_blocked_sellers_lot(self):
        archived = self.make_lot("Архів", "10.00", status=Lot.Status.ARCHIVED)

        own = self.buy(user=self.seller)
        hidden = self.buy(lot=archived)
        self.seller.is_active = False
        self.seller.save()
        blocked = self.buy()

        self.assertEqual(own.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(hidden.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(blocked.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Order.objects.exists())

    def test_full_flow_reveals_contacts_after_confirmation_and_sells_lot(self):
        order_id = self.buy().data["id"]

        self.client.force_authenticate(self.buyer)
        pending = self.client.get(reverse("order-detail", args=[order_id]))
        confirmed = self.act(self.seller, order_id, "confirm")
        completed = self.act(self.buyer, order_id, "complete")

        self.assertIsNone(pending.data["contacts"])
        self.assertEqual(confirmed.data["status"], "confirmed")
        self.assertEqual(confirmed.data["contacts"]["email"], "buyer@ukma.edu.ua")
        self.assertEqual(completed.data["status"], "completed")
        self.assertEqual(completed.data["contacts"]["phone"], "+380501112233")
        self.assertEqual(self.refresh_lot(), Lot.Status.SOLD)

    def test_roles_are_enforced(self):
        order_id = self.buy().data["id"]

        buyer_confirms = self.act(self.buyer, order_id, "confirm")
        seller_completes_pending = self.act(self.seller, order_id, "complete")
        stranger_cancels = self.act(self.stranger, order_id, "cancel")
        self.act(self.seller, order_id, "confirm")
        seller_completes = self.act(self.seller, order_id, "complete")

        self.assertEqual(buyer_confirms.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(seller_completes_pending.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(stranger_cancels.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(seller_completes.status_code, status.HTTP_403_FORBIDDEN)

    def test_cancel_returns_lot_to_sale_and_closed_order_stays_closed(self):
        order_id = self.buy().data["id"]

        cancelled = self.act(self.seller, order_id, "cancel")
        again = self.act(self.buyer, order_id, "cancel")
        rebuy = self.buy(user=self.stranger)

        self.assertEqual(cancelled.data["status"], "cancelled")
        self.assertEqual(cancelled.data["cancelled_by"], self.seller.id)
        self.assertEqual(again.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(rebuy.status_code, status.HTTP_201_CREATED)

    def test_list_is_split_by_role(self):
        self.buy()
        other = Lot.objects.create(user=self.buyer, title="Книга", price=Decimal("50"), description="x")
        self.buy(user=self.seller, lot=other)

        self.client.force_authenticate(self.buyer)
        purchases = self.client.get(self.list_url, {"role": "buyer"})
        sales = self.client.get(self.list_url, {"role": "seller"})
        everything = self.client.get(self.list_url)
        self.client.force_authenticate(self.stranger)
        stranger = self.client.get(self.list_url)

        self.assertEqual([o["lot"]["id"] for o in purchases.data["results"]], [self.lot.id])
        self.assertEqual([o["lot"]["id"] for o in sales.data["results"]], [other.id])
        self.assertEqual(everything.data["count"], 2)
        self.assertEqual(stranger.data["count"], 0)

    def test_checkout_orders_available_lots_and_keeps_the_rest(self):
        lamp_two = self.make_lot("Ще лампа", "200.00")
        CartItem.objects.create(user=self.buyer, lot=self.lot)
        CartItem.objects.create(user=self.buyer, lot=lamp_two)
        self.buy(user=self.stranger, lot=lamp_two)

        self.client.force_authenticate(self.buyer)
        response = self.client.post(self.checkout_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([o["lot"]["id"] for o in response.data["orders"]], [self.lot.id])
        self.assertEqual(response.data["failed"][0]["lot_id"], lamp_two.id)
        self.assertEqual(list(CartItem.objects.filter(user=self.buyer).values_list("lot_id", flat=True)), [lamp_two.id])

    def test_owner_cannot_touch_reserved_lot_or_set_sale_statuses(self):
        free = self.make_lot("Вільний", "10.00")
        self.buy()
        self.client.force_authenticate(self.seller)
        detail = reverse("lot-detail", args=[self.lot.id])

        edit_reserved = self.client.patch(detail, {"price": "1.00"}, format="json")
        delete_reserved = self.client.delete(detail)
        mark_sold = self.client.patch(reverse("lot-detail", args=[free.id]), {"status": "sold"}, format="json")
        archive = self.client.patch(reverse("lot-detail", args=[free.id]), {"status": "archived"}, format="json")

        self.assertEqual(edit_reserved.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(delete_reserved.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(mark_sold.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(archive.status_code, status.HTTP_200_OK)
        self.assertEqual(self.refresh_lot(), Lot.Status.RESERVED)

    def test_guest_has_no_access(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_attention_counts_what_waits_for_me(self):
        attention_url = reverse("order-attention")
        order_id = self.buy().data["id"]
        second = self.make_lot("Книга", "20.00")
        self.buy(lot=second)

        self.client.force_authenticate(self.seller)
        seller_before = self.client.get(attention_url).data
        self.act(self.seller, order_id, "confirm")
        self.client.force_authenticate(self.seller)
        seller_after = self.client.get(attention_url).data
        self.client.force_authenticate(self.buyer)
        buyer = self.client.get(attention_url).data

        self.assertEqual(seller_before, {"to_confirm": 2, "to_receive": 0})
        self.assertEqual(seller_after, {"to_confirm": 1, "to_receive": 0})
        self.assertEqual(buyer, {"to_confirm": 0, "to_receive": 1})
