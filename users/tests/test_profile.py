import shutil
import tempfile
from io import BytesIO
from unittest import mock

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import User

MEDIA_ROOT = tempfile.mkdtemp()


def make_photo(size=(1200, 800), image_format='JPEG', with_exif=False):
    image = Image.new('RGB', size, color=(194, 65, 12))
    exif = Image.Exif()
    if with_exif:
        exif[0x010F] = 'Phone maker'
    buffer = BytesIO()
    image.save(buffer, format=image_format, exif=exif)
    return SimpleUploadedFile(f'photo.{image_format.lower()}', buffer.getvalue(), content_type='image/jpeg')


class ProfileFieldsTests(APITestCase):
    url = reverse('users:me')

    def setUp(self):
        self.user = User.objects.create_user(email='student@ukma.edu.ua')
        self.client.force_authenticate(self.user)

    def test_patch_updates_contacts(self):
        response = self.client.patch(self.url, {'phone': '+380 67 123 45 67', 'discord': 'ivan.petrenko'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, '+380 67 123 45 67')
        self.assertEqual(self.user.discord, 'ivan.petrenko')

    def test_discord_is_normalized(self):
        response = self.client.patch(self.url, {'discord': ' @Ivan_P '})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['discord'], 'ivan_p')

    def test_invalid_discord_is_rejected(self):
        for discord in ('a', 'ivan petrenko', 'ivan..p', 'ivan#1234', 'x' * 33):
            with self.subTest(discord=discord):
                response = self.client.patch(self.url, {'discord': discord})

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn('discord', response.data)

    def test_contacts_can_be_cleared(self):
        self.user.phone = '+380671234567'
        self.user.save()

        response = self.client.patch(self.url, {'phone': ''})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, '')

    def test_invalid_phone_is_rejected(self):
        response = self.client.patch(self.url, {'phone': 'call me maybe'})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('phone', response.data)

    def test_avatar_cannot_be_set_through_patch(self):
        response = self.client.patch(self.url, {'avatar': 'avatars/someone-else.webp'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)


@override_settings(MEDIA_ROOT=MEDIA_ROOT, STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class AvatarTests(APITestCase):
    url = reverse('users:me-avatar')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = User.objects.create_user(email='student@ukma.edu.ua')
        self.client.force_authenticate(self.user)

    def upload(self, photo):
        return self.client.put(self.url, {'avatar': photo}, format='multipart')

    def test_requires_authentication(self):
        self.client.force_authenticate(None)

        response = self.upload(make_photo())

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_upload_stores_small_square_webp(self):
        response = self.upload(make_photo(size=(1200, 800)))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar.name.startswith('avatars/'))
        self.assertTrue(response.data['avatar'].endswith('.webp'))
        with Image.open(self.user.avatar.path) as stored:
            self.assertEqual(stored.format, 'WEBP')
            self.assertEqual(stored.size, (512, 512))

    def test_exif_metadata_is_stripped(self):
        self.upload(make_photo(with_exif=True))

        self.user.refresh_from_db()
        with Image.open(self.user.avatar.path) as stored:
            self.assertFalse(stored.getexif())

    def test_file_name_does_not_reveal_user(self):
        self.upload(make_photo())

        self.user.refresh_from_db()
        self.assertNotIn('student', self.user.avatar.name)
        self.assertNotIn('photo', self.user.avatar.name)

    def test_not_an_image_is_rejected(self):
        fake = SimpleUploadedFile('photo.jpg', b'definitely not an image', content_type='image/jpeg')

        response = self.upload(fake)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_too_big_file_is_rejected(self):
        with mock.patch('users.serializers.AVATAR_MAX_UPLOAD_SIZE', 100):
            response = self.upload(make_photo())

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_new_avatar_replaces_and_deletes_old_file(self):
        self.upload(make_photo())
        self.user.refresh_from_db()
        old_name = self.user.avatar.name

        self.upload(make_photo(image_format='PNG'))

        self.user.refresh_from_db()
        self.assertNotEqual(self.user.avatar.name, old_name)
        self.assertFalse(default_storage.exists(old_name))
        self.assertTrue(default_storage.exists(self.user.avatar.name))

    def test_delete_removes_avatar_and_file(self):
        self.upload(make_photo())
        self.user.refresh_from_db()
        name = self.user.avatar.name

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)
        self.assertFalse(default_storage.exists(name))

    def test_delete_without_avatar_is_fine(self):
        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
