from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from users.models import User
from users.services import issue_tokens


class IssueTokensTests(APITestCase):
    def test_tokens_carry_user_id_and_role(self):
        user = User.objects.create_user(email='admin@ukma.edu.ua', role=User.Role.ADMIN)

        tokens = issue_tokens(user)

        access = AccessToken(tokens['access'])
        self.assertEqual(str(access['user_id']), str(user.id))
        self.assertEqual(access['role'], User.Role.ADMIN)


class RefreshAndLogoutTests(APITestCase):
    def setUp(self):
        cache.clear()
        user = User.objects.create_user(email='student@ukma.edu.ua')
        self.refresh = issue_tokens(user)['refresh']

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

    def test_blocked_user_cannot_refresh(self):
        User.objects.update(is_active=False)

        response = self.client.post(reverse('users:token-refresh'), {'refresh': self.refresh})

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class MeTests(APITestCase):
    url = reverse('users:me')

    def setUp(self):
        self.user = User.objects.create_user(
            email='student@ukma.edu.ua', first_name='Іван', last_name='Петренко',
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
        self.assertNotIn('microsoft_oid', response.data)

    def test_works_with_bearer_token(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {issue_tokens(self.user)["access"]}')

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

        self.client.patch(self.url, {'role': 'admin', 'email': 'other@ukma.edu.ua'})

        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.USER)
        self.assertEqual(self.user.email, 'student@ukma.edu.ua')

    def test_put_is_not_allowed(self):
        self.client.force_authenticate(self.user)

        response = self.client.put(self.url, {'first_name': 'X', 'last_name': 'Y'})

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
