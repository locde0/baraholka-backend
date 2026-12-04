import io
from decimal import Decimal
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from lots.models import Lot
from users.models import User

OLD_S3_URL = (
    "https://baraholka-media.s3.eu-north-1.amazonaws.com/lots/1/photo.jpg"
    "?X-Amz-Expires=3600&X-Amz-Signature=expired"
)


class LotFrontendApiTests(APITestCase):
    list_url = reverse("lot-list")

    def setUp(self):
        self.seller = User.objects.create_user(email="seller@ukma.edu.ua", first_name="Олена", last_name="Коваль")
        self.lot = Lot.objects.create(user=self.seller, title="Настільна лампа", price=Decimal("150.00"),
                                      description="Тепле світло")

    def results(self, response):
        return response.data["results"]

    def test_list_is_paginated(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertIn("next", response.data)

    def test_guest_sees_public_seller_without_email(self):
        lot = self.results(self.client.get(self.list_url))[0]

        self.assertNotIn("seller_email", lot)
        self.assertEqual(lot["seller"]["id"], self.seller.id)
        self.assertEqual(lot["seller"]["first_name"], "Олена")
        self.assertIn("avatar", lot["seller"])
        self.assertNotIn("email", lot["seller"])

    def test_title_is_required_and_searchable(self):
        self.client.force_authenticate(self.seller)

        missing = self.client.post(self.list_url, {"price": "10", "description": "x"}, format="json")
        found = self.client.get(self.list_url, {"search": "лампа"})

        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", missing.data)
        self.assertEqual([item["id"] for item in self.results(found)], [self.lot.id])

    @patch("lots.serializers.default_storage.url", return_value="https://fresh.example/lots/1/photo.jpg?sig=new")
    def test_own_photos_get_fresh_links_and_foreign_stay_as_is(self, mock_url):
        self.lot.photos = [OLD_S3_URL, "/media/lots/1/local.jpg", "https://example.com/other.jpg"]
        self.lot.save()

        photos = self.client.get(reverse("lot-detail", args=[self.lot.id])).data["photos"]

        self.assertEqual(photos[:2], ["https://fresh.example/lots/1/photo.jpg?sig=new"] * 2)
        self.assertEqual(photos[2], "https://example.com/other.jpg")
        mock_url.assert_any_call("lots/1/photo.jpg")
        mock_url.assert_any_call("lots/1/local.jpg")

    def test_blocked_seller_lots_are_hidden(self):
        self.seller.is_active = False
        self.seller.save()

        listed = self.client.get(self.list_url)
        detail = self.client.get(reverse("lot-detail", args=[self.lot.id]))

        self.assertEqual(listed.data["count"], 0)
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)

    @patch("lots.views.default_storage.url", return_value="/media/lots/1/photo.webp")
    @patch("lots.views.default_storage.save", return_value="lots/1/photo.webp")
    def test_webp_upload_returns_absolute_url(self, mock_save, mock_url):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, format="WEBP")
        image = SimpleUploadedFile("photo.webp", buffer.getvalue(), content_type="image/webp")
        self.client.force_authenticate(self.seller)

        response = self.client.post(reverse("lot-upload-photo"), {"image": image}, format="multipart")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["url"], "http://testserver/media/lots/1/photo.webp")

    def test_negative_price_message(self):
        self.client.force_authenticate(self.seller)

        response = self.client.post(self.list_url, {"title": "x", "price": "-1", "description": "x"}, format="json")

        self.assertEqual(response.data["price"], ["Ціна не може бути від'ємною"])
