from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import User


class PublicProfileTests(APITestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(email='buyer@ukma.edu.ua')
        self.seller = User.objects.create_user(
            email='seller@ukma.edu.ua', first_name='Олена', last_name='Коваль',
            phone='+380671234567', discord='olena.k',
        )
        self.url = reverse('users:detail', args=[self.seller.id])

    def test_requires_authentication(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_shows_public_fields(self):
        self.client.force_authenticate(self.viewer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], self.seller.id)
        self.assertEqual(response.data['first_name'], 'Олена')
        self.assertEqual(response.data['last_name'], 'Коваль')
        self.assertIsNone(response.data['avatar'])
        self.assertIn('date_joined', response.data)

    def test_hides_private_fields(self):
        self.client.force_authenticate(self.viewer)

        response = self.client.get(self.url)

        for field in ('email', 'phone', 'discord', 'role', 'microsoft_oid', 'is_active', 'password'):
            with self.subTest(field=field):
                self.assertNotIn(field, response.data)

    def test_blocked_user_is_not_found(self):
        self.seller.is_active = False
        self.seller.save()
        self.client.force_authenticate(self.viewer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unknown_user_is_not_found(self):
        self.client.force_authenticate(self.viewer)

        response = self.client.get(reverse('users:detail', args=[999999]))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_is_read_only(self):
        self.client.force_authenticate(self.viewer)

        response = self.client.patch(self.url, {'first_name': 'Зламано'})

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.first_name, 'Олена')
