import time
from types import SimpleNamespace
from unittest import mock

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from users.models import User
from users.services import split_name

CLIENT_ID = '11111111-1111-1111-1111-111111111111'
TENANT_ID = '22222222-2222-2222-2222-222222222222'
ISSUER = f'https://login.microsoftonline.com/{TENANT_ID}/v2.0'

MICROSOFT_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ATTACKER_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_id_token(key=MICROSOFT_PRIVATE_KEY, **overrides):
    now = int(time.time())
    claims = {
        'aud': CLIENT_ID,
        'iss': ISSUER,
        'tid': TENANT_ID,
        'oid': 'oid-student-1',
        'preferred_username': 'Student@ukma.edu.ua',
        'name': 'Петренко Іван Миколайович',
        'iat': now,
        'nbf': now,
        'exp': now + 3600,
        **overrides,
    }
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm='RS256')


class FakeJwksClient:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=MICROSOFT_PRIVATE_KEY.public_key())


@override_settings(MICROSOFT_CLIENT_ID=CLIENT_ID, MICROSOFT_TENANT_ID=TENANT_ID, ALLOWED_EMAIL_DOMAINS=['ukma.edu.ua'])
class MicrosoftLoginTests(APITestCase):
    url = reverse('users:microsoft-login')

    def setUp(self):
        cache.clear()
        patcher = mock.patch('users.services.get_jwks_client', return_value=FakeJwksClient())
        patcher.start()
        self.addCleanup(patcher.stop)

    def login(self, id_token):
        return self.client.post(self.url, {'id_token': id_token})

    def test_first_login_creates_verified_user_without_password(self):
        response = self.login(make_id_token())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

        user = User.objects.get()
        self.assertEqual(user.email, 'student@ukma.edu.ua')
        self.assertEqual(user.microsoft_oid, 'oid-student-1')
        self.assertEqual((user.first_name, user.last_name), ('Іван', 'Петренко'))
        self.assertTrue(user.is_email_verified)
        self.assertFalse(user.has_usable_password())
        self.assertIsNotNone(user.last_login)
        self.assertEqual(AccessToken(response.data['access'])['role'], User.Role.USER)

    def test_given_and_family_name_claims_take_priority(self):
        self.login(make_id_token(given_name='Олена', family_name='Коваль', name='Коваль Олена'))

        user = User.objects.get()
        self.assertEqual((user.first_name, user.last_name), ('Олена', 'Коваль'))

    def test_full_name_is_read_surname_first(self):
        cases = {
            'Петренко Іван': ('Іван', 'Петренко'),
            'Петренко': ('Петренко', ''),
            '': ('', ''),
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(split_name({'name': name}), expected)

    def test_second_login_finds_same_user(self):
        self.login(make_id_token())

        response = self.login(make_id_token())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(User.objects.count(), 1)

    def test_existing_account_is_linked_by_email_and_keeps_role(self):
        admin = User.objects.create_superuser(email='student@ukma.edu.ua', password='Admin-Pass-2026!')

        response = self.login(make_id_token())

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(User.objects.count(), 1)
        admin.refresh_from_db()
        self.assertEqual(admin.microsoft_oid, 'oid-student-1')
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertEqual(AccessToken(response.data['access'])['role'], User.Role.ADMIN)

    def test_email_claim_is_used_when_present(self):
        self.login(make_id_token(email='ivan.petrenko@ukma.edu.ua'))

        self.assertEqual(User.objects.get().email, 'ivan.petrenko@ukma.edu.ua')

    def test_token_for_another_app_is_rejected(self):
        response = self.login(make_id_token(aud='someone-elses-app'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data['code'], 'invalid_token')
        self.assertFalse(User.objects.exists())

    def test_token_from_another_tenant_is_rejected(self):
        other_tenant = '33333333-3333-3333-3333-333333333333'
        for overrides in (
            {'tid': other_tenant},
            {'iss': f'https://login.microsoftonline.com/{other_tenant}/v2.0', 'tid': other_tenant},
        ):
            with self.subTest(**overrides):
                response = self.login(make_id_token(**overrides))

                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_expired_token_is_rejected(self):
        past = int(time.time()) - 7200

        response = self.login(make_id_token(iat=past, nbf=past, exp=past + 600))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_forged_signature_is_rejected(self):
        response = self.login(make_id_token(key=ATTACKER_PRIVATE_KEY))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_token_without_oid_is_rejected(self):
        response = self.login(make_id_token(oid=None))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_garbage_is_rejected(self):
        response = self.login('not-a-jwt')

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_foreign_email_domain_is_rejected(self):
        for email in ('student@gmail.com', 'x@ukma.edu.ua.evil.com'):
            with self.subTest(email=email):
                response = self.login(make_id_token(preferred_username=email))

                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(response.data['code'], 'domain_not_allowed')
        self.assertFalse(User.objects.exists())

    def test_blocked_user_is_rejected(self):
        self.login(make_id_token())
        User.objects.update(is_active=False)

        response = self.login(make_id_token())

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data['code'], 'user_blocked')

    def test_id_token_is_required(self):
        response = self.client.post(self.url, {})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_ignores_stale_authorization_header(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer broken.token.value')

        response = self.login(make_id_token())

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_is_throttled(self):
        for _ in range(30):
            self.client.post(self.url, {})

        response = self.client.post(self.url, {})

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @override_settings(MICROSOFT_CLIENT_ID='', MICROSOFT_TENANT_ID='')
    def test_not_configured(self):
        response = self.login(make_id_token())

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)


class MicrosoftConfigTests(APITestCase):
    url = reverse('users:microsoft-config')

    @override_settings(MICROSOFT_CLIENT_ID=CLIENT_ID, MICROSOFT_TENANT_ID=TENANT_ID)
    def test_returns_public_ids(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {'client_id': CLIENT_ID, 'tenant_id': TENANT_ID})

    @override_settings(MICROSOFT_CLIENT_ID='', MICROSOFT_TENANT_ID='')
    def test_not_configured(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
