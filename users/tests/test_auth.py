from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from users.models import User

PASSWORD = 'StrongPass123!'


class LoginTests(APITestCase):
    url = reverse('users:token')

    def setUp(self):
        self.user = User.objects.create_user(
            email='student@ukma.edu.ua', password=PASSWORD, is_email_verified=True,
        )

    def test_login_returns_token_pair_with_role(self):
        response = self.client.post(self.url, {'email': 'student@ukma.edu.ua', 'password': PASSWORD})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        access = AccessToken(response.data['access'])
        self.assertEqual(access['user_id'], str(self.user.id))
        self.assertEqual(access['role'], User.Role.USER)

    def test_login_email_is_case_insensitive(self):
        response = self.client.post(self.url, {'email': 'Student@UKMA.edu.ua', 'password': PASSWORD})

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_wrong_password(self):
        response = self.client.post(self.url, {'email': 'student@ukma.edu.ua', 'password': 'wrong'})

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_unknown_email(self):
        response = self.client.post(self.url, {'email': 'nobody@ukma.edu.ua', 'password': PASSWORD})

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_unverified_email_is_rejected(self):
        self.user.is_email_verified = False
        self.user.save()

        response = self.client.post(self.url, {'email': 'student@ukma.edu.ua', 'password': PASSWORD})

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data['detail'].code, 'email_not_verified')

    def test_login_blocked_user_is_rejected(self):
        self.user.is_active = False
        self.user.save()

        response = self.client.post(self.url, {'email': 'student@ukma.edu.ua', 'password': PASSWORD})

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class RefreshAndLogoutTests(APITestCase):
    def setUp(self):
        User.objects.create_user(email='student@ukma.edu.ua', password=PASSWORD, is_email_verified=True)
        response = self.client.post(
            reverse('users:token'), {'email': 'student@ukma.edu.ua', 'password': PASSWORD},
        )
        self.refresh = response.data['refresh']

    def test_refresh_returns_new_pair(self):
        response = self.client.post(reverse('users:token-refresh'), {'refresh': self.refresh})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertNotEqual(response.data['refresh'], self.refresh)

    def test_rotated_refresh_cannot_be_reused(self):
        self.client.post(reverse('users:token-refresh'), {'refresh': self.refresh})

        response = self.client.post(reverse('users:token-refresh'), {'refresh': self.refresh})

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh(self):
        response = self.client.post(reverse('users:logout'), {'refresh': self.refresh})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.post(reverse('users:token-refresh'), {'refresh': self.refresh})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class MeTests(APITestCase):
    url = reverse('users:me')

    def setUp(self):
        self.user = User.objects.create_user(
            email='student@ukma.edu.ua', password=PASSWORD, is_email_verified=True,
            first_name='Іван', last_name='Петренко',
        )

    def test_requires_authentication(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_returns_current_user(self):
        self.client.force_authenticate(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['email'], 'student@ukma.edu.ua')
        self.assertEqual(response.data['first_name'], 'Іван')
        self.assertNotIn('password', response.data)

    def test_works_with_bearer_token(self):
        login = self.client.post(reverse('users:token'), {'email': 'student@ukma.edu.ua', 'password': PASSWORD})
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login.data["access"]}')

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_patch_updates_name(self):
        self.client.force_authenticate(self.user)

        response = self.client.patch(self.url, {'first_name': 'Олена'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Олена')

    def test_patch_cannot_escalate_role_or_change_email(self):
        self.client.force_authenticate(self.user)

        self.client.patch(self.url, {'role': 'admin', 'email': 'other@ukma.edu.ua', 'is_email_verified': False})

        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.USER)
        self.assertEqual(self.user.email, 'student@ukma.edu.ua')
        self.assertTrue(self.user.is_email_verified)

    def test_put_is_not_allowed(self):
        self.client.force_authenticate(self.user)

        response = self.client.put(self.url, {'first_name': 'X', 'last_name': 'Y'})

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
