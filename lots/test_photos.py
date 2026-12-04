import io
import shutil
import tempfile

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import User

MEDIA_ROOT = tempfile.mkdtemp()
GPS_TAG = 0x8825
ORIENTATION_TAG = 0x0112


def phone_photo(size=(4000, 3000), orientation=6):
    image = Image.new("RGB", size, "orange")
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = orientation
    exif[GPS_TAG] = {1: "N", 2: (50.0, 27.0, 50.0)}
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile("IMG_0001.jpg", buffer.getvalue(), content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA_ROOT, STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class LotPhotoProcessingTests(APITestCase):
    upload_url = reverse("lot-upload-photo")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user(email="seller@ukma.edu.ua")
        self.client.force_authenticate(self.user)

    def upload(self, file):
        response = self.client.post(self.upload_url, {"image": file}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        path = response.data["url"].split("/media/", 1)[1]
        return path, Image.open(default_storage.open(path))

    def test_phone_photo_is_rotated_shrunk_and_stripped(self):
        path, image = self.upload(phone_photo())

        self.assertEqual(image.format, "WEBP")
        self.assertEqual(image.size, (1200, 1600))
        self.assertEqual(len(image.getexif()), 0)
        self.assertRegex(path, r"^lots/[0-9a-f]{32}\.webp$")
        self.assertNotIn(f"/{self.user.id}/", path)

    def test_small_photo_keeps_its_size(self):
        _, image = self.upload(phone_photo(size=(800, 600), orientation=1))

        self.assertEqual(image.size, (800, 600))

    def test_transparent_png_keeps_transparency(self):
        buffer = io.BytesIO()
        Image.new("RGBA", (100, 100), (0, 0, 0, 0)).save(buffer, format="PNG")
        png = SimpleUploadedFile("logo.png", buffer.getvalue(), content_type="image/png")

        _, image = self.upload(png)

        self.assertEqual(image.mode, "RGBA")
