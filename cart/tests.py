from decimal import Decimal

from django.urls import reverse
from django.contrib.auth import get_user_model

from rest_framework import status
from rest_framework.test import APITestCase

from lots.models import Lot
from cart.models import CartItem

User = get_user_model()


class CartAPITest(APITestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            email="seller@ukma.edu.ua",
            password="StrongPassword123!"
        )
        self.buyer = User.objects.create_user(
            email="buyer@ukma.edu.ua",
            password="StrongPassword123!",
        )
        self.another_buyer = User.objects.create_user(
            email="other@ukma.edu.ua",
            password="StrongPassword123!",
        )
        self.lot_1 = Lot.objects.create(
            user=self.seller,
            price=Decimal("250.00"),
            condition=Lot.Condition.USED,
            status=Lot.Status.ACTIVE,
            description="В'язана іграшка",
        )
        self.lot_2 = Lot.objects.create(
            user=self.seller,
            price=Decimal("150.00"),
            condition=Lot.Condition.NEW,
            status=Lot.Status.ACTIVE,
            description="Старі навушники",
        )
        self.sold_lot = Lot.objects.create(
            user=self.seller,
            price=Decimal("900.00"),
            status=Lot.Status.SOLD,
            description="Проданий монітор",
        )
        self.cart_url = reverse("cart-item-list")
        self.summary_url = reverse("cart-item-summary")
        self.clear_url = reverse("cart-item-clear-cart")

    def test_guest_cannot_access_cart(self):
        response = self.client.get(self.cart_url)
        self.assertIn(response.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

    def test_add_lot_to_cart_and_prevent_duplicates_own_or_sold(self):
        self.client.force_authenticate(user=self.buyer)

        res_add = self.client.post(self.cart_url, {"lot_id": self.lot_1.id}, format="json")
        self.assertEqual(res_add.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_add.data["lot_details"]["id"], self.lot_1.id)

        res_dup = self.client.post(self.cart_url, {"lot_id": self.lot_1.id}, format="json")
        self.assertEqual(res_dup.status_code, status.HTTP_400_BAD_REQUEST)

        res_sold = self.client.post(self.cart_url, {"lot_id": self.sold_lot.id}, format="json")
        self.assertEqual(res_sold.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.force_authenticate(user=self.seller)
        res_own = self.client.post(self.cart_url, {"lot_id": self.lot_1.id}, format="json")
        self.assertEqual(res_own.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cart_isolation_between_users(self):
        item = CartItem.objects.create(user=self.buyer, lot=self.lot_1)
        self.assertIn(str(item.id), str(item))

        self.client.force_authenticate(user=self.another_buyer)
        
        res_list = self.client.get(self.cart_url)
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)

        results = res_list.data["results"] if "results" in res_list.data else res_list.data
        self.assertEqual(len(results), 0)

        detail_url = reverse("cart-item-detail", kwargs={"pk": item.pk})
        res_del = self.client.delete(detail_url)
        self.assertEqual(res_del.status_code, status.HTTP_404_NOT_FOUND)

    def test_cart_summary_delete_and_clear(self):
        CartItem.objects.create(user=self.buyer, lot=self.lot_1)
        item_2 = CartItem.objects.create(user=self.buyer, lot=self.lot_2)

        self.client.force_authenticate(user=self.buyer)

        res_summary = self.client.get(self.summary_url)
        self.assertEqual(res_summary.status_code, status.HTTP_200_OK)
        self.assertEqual(res_summary.data["items_count"], 2)
        self.assertEqual(Decimal(str(res_summary.data["total_price"])), Decimal("400.00"))

        detail_url = reverse("cart-item-detail", kwargs={"pk": item_2.pk})
        res_del = self.client.delete(detail_url)
        self.assertEqual(res_del.status_code, status.HTTP_204_NO_CONTENT)
        
        res_clear = self.client.delete(self.clear_url)
        self.assertEqual(res_clear.status_code, status.HTTP_200_OK)
        self.assertEqual(res_clear.data["deleted"], 1)
        self.assertEqual(CartItem.objects.filter(user=self.buyer).count(), 0)

    def test_summary_counts_only_available_lots(self):
        CartItem.objects.create(user=self.buyer, lot=self.lot_1)
        CartItem.objects.create(user=self.buyer, lot=self.lot_2)
        self.lot_2.status = Lot.Status.RESERVED
        self.lot_2.save()

        self.client.force_authenticate(user=self.buyer)
        res_summary = self.client.get(self.summary_url)

        self.assertEqual(res_summary.data["items_count"], 2)
        self.assertEqual(Decimal(str(res_summary.data["total_price"])), Decimal("250.00"))

    def test_cannot_add_lot_of_blocked_seller(self):
        self.seller.is_active = False
        self.seller.save()

        self.client.force_authenticate(user=self.buyer)
        response = self.client.post(self.cart_url, {"lot_id": self.lot_1.id}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
