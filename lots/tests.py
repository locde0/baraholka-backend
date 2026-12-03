import io
from decimal import Decimal
from unittest.mock import patch
from PIL import Image

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile

from rest_framework.test import APITestCase
from rest_framework import status

from lots.models import Lot


User = get_user_model()


def create_test_image(filename="test.png", fmt="PNG", size=(10, 10)):
    buffer = io.BytesIO()
    image = Image.new("RGB", size, color="blue")
    image.save(buffer, format=fmt)
    buffer.seek(0)
    content_type = f"image/{fmt.lower()}"
    return SimpleUploadedFile(filename, buffer.read(), content_type=content_type)


class LotAPITest(APITestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            username="seller_ivan",
            email="seller@ukma.edu.ua",
            password="StrongPassword123",
            first_name="Іван",
            last_name="Коваленко"
        )
        self.other_user = User.objects.create_user(
            username="buyer_user",
            email="buyer@ukma.edu.ua",
            password="StrongPassword123!"
        )
        self.active_lot = Lot.objects.create(
            user=self.seller,
            price=Decimal("350.00"),
            condition=Lot.Condition.USED,
            status=Lot.Status.ACTIVE,
            description="В'язана іграшка",
            photos=["https://cdn.example.com/lot1.jpg"]
        )
        self.sold_lot = Lot.objects.create(
            user=self.seller,
            price=Decimal("1200.00"),
            condition=Lot.Condition.NEW,
            status=Lot.Status.SOLD,
            description="Навушники",
            photos=[]
        )
        self.list_url = reverse("lot-list")
        self.detail_url = reverse("lot-detail", kwargs={"pk": self.active_lot.pk})
        self.upload_url = reverse("lot-upload-photo")

    def test_guest_can_list_only_active_lots(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        results = response.data["results"] if "results" in response.data else response.data
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.active_lot.id)
        self.assertEqual(results[0]["seller_name"], "Іван Коваленко")

    def test_filter_lots_by_status_condition_and_user(self):
        response = self.client.get(
            self.list_url,
            {
                "status": Lot.Status.SOLD, 
                "condition": Lot.Condition.NEW,
                "user_id": self.seller.id
            }
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        results = response.data["result"] if "results" in response.data else response.data
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.sold_lot.id)

    def test_guest_cannot_create_lot(self):
        payload = {
            "price": "100.00",
            "condition": Lot.Condition.NEW,
            "description": "Новий лот",
            "photos": []
        }
        response = self.client.post(self.list_url, payload, format="json")
        self.assertIn(response.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

    def test_create_lot_valdation_errors(self):
        self.client.force_authenticate(user=self.seller)

        res_price = self.client.post(
            self.list_url,
            {
                "price": "-10.00",
                "description": "Test",
                "photos": []
            },
            format="json"
        )
        self.assertEqual(res_price.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("price", res_price.data)

        res_not_list = self.client.post(
            self.list_url,
            {
                "price": "10.00",
                "description": "Test",
                "photos": "not-a-list"
            },
            format="json"
        )
        self.assertEqual(res_not_list.status_code, status.HTTP_400_BAD_REQUEST)

        res_too_many = self.client.post(
            self.list_url,
            {
                "price": "100.00",
                "description": "Test",
                "photos": ["https://a.com/1.jpg"] * 11
            },
            format="json"
        )
        self.assertEqual(res_too_many.status_code, status.HTTP_400_BAD_REQUEST)

        res_not_str = self.client.post(
            self.list_url,
            {
                "price": "10.00",
                "description": "Test",
                "photos": [12345]
            },
            format="json"
        )
        self.assertEqual(res_not_str.status_code, status.HTTP_400_BAD_REQUEST)

        res_bad_url = self.client.post(
            self.list_url,
            {
                "price": "10.00",
                "description": "Test",
                "photos": ["javascript:alert(1)"]
            },
            format="json"
        )
        self.assertEqual(res_bad_url.status_code, status.HTTP_400_BAD_REQUEST)

    def test_owner_can_update_and_delete_lot_but_other_cannot(self):
        self.client.force_authenticate(user=self.other_user)
        res_forbidden = self.client.patch(
            self.detail_url, 
            {"price": "200.00"}, 
            format="json"
        )
        self.assertEqual(res_forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.seller)
        res_ok = self.client.patch(
            self.detail_url,
            {"price": "300.00"},
            format="json"
        )
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ok.data["price"], "300.00")

        res_del = self.client.delete(self.detail_url)
        self.assertEqual(res_del.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Lot.objects.filter(pk=self.active_lot.pk).exists())

    @patch("lots.views.default_storage.url", return_value="https://cdn.example.com/lots/1/photo.png")
    @patch("lots.views.default_storage.save", return_value="lots/1/photo.png")
    def test_upload_photo_success_and_validation(self, mock_save, mock_url):
        self.client.force_authenticate(user=self.seller)

        valid_img = create_test_image("ok.png", "PNG")
        res_ok = self.client.post(self.upload_url, {"image": valid_img}, format="multipart")
        self.assertEqual(res_ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_ok.data["url"], "https://cdn.example.com/lots/1/photo.png")

        gif_img = create_test_image("anim.gif", "GIF")
        res_gif = self.client.post(self.upload_url, {"image": gif_img}, format="multipart")
        self.assertEqual(res_gif.status_code, status.HTTP_400_BAD_REQUEST)

        big_img = create_test_image("big.png", "PNG")
        big_img.seek(0, 2)
        big_img.write(b"\x00" * (5 * 1024 * 1024 + 1024))
        big_img.seek(0)
        res_big = self.client.post(self.upload_url, {"image": big_img}, format="multipart")
        self.assertEqual(res_big.status_code, status.HTTP_400_BAD_REQUEST)

    def test_lot_str_representation(self):
        self.assertIn(str(self.active_lot.id), str(self.active_lot))
