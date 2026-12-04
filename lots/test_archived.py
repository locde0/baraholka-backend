from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from lots.models import Lot
from users.models import User


class ArchivedLotVisibilityTests(APITestCase):
    list_url = reverse("lot-list")

    def setUp(self):
        self.seller = User.objects.create_user(email="seller@ukma.edu.ua")
        self.buyer = User.objects.create_user(email="buyer@ukma.edu.ua")
        self.active = Lot.objects.create(user=self.seller, title="Лампа", price=Decimal("100"), description="x")
        self.archived = Lot.objects.create(user=self.seller, title="Чайник", price=Decimal("200"), description="x",
                                           status=Lot.Status.ARCHIVED)
        self.sold = Lot.objects.create(user=self.seller, title="Книга", price=Decimal("50"), description="x",
                                       status=Lot.Status.SOLD)
        self.detail_url = reverse("lot-detail", args=[self.archived.id])

    def ids(self, response):
        return {lot["id"] for lot in response.data["results"]}

    def test_guest_and_other_user_get_404_for_archived_lot(self):
        guest = self.client.get(self.detail_url)
        self.client.force_authenticate(self.buyer)
        other = self.client.get(self.detail_url)

        self.assertEqual(guest.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(other.status_code, status.HTTP_404_NOT_FOUND)

    def test_owner_sees_and_restores_archived_lot(self):
        self.client.force_authenticate(self.seller)

        response = self.client.get(self.detail_url)
        restored = self.client.patch(self.detail_url, {"status": "active"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(restored.status_code, status.HTTP_200_OK)

    def test_seller_listing_hides_archive_from_others(self):
        params = {"user_id": self.seller.id}

        guest = self.client.get(self.list_url, params)
        guest_archive = self.client.get(self.list_url, {**params, "status": "archived"})
        self.client.force_authenticate(self.seller)
        owner_archive = self.client.get(self.list_url, {**params, "status": "archived"})

        self.assertEqual(self.ids(guest), {self.active.id, self.sold.id})
        self.assertEqual(self.ids(guest_archive), set())
        self.assertEqual(self.ids(owner_archive), {self.archived.id})

    def test_sold_lot_stays_visible(self):
        response = self.client.get(reverse("lot-detail", args=[self.sold.id]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
