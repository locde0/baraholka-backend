from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from users.models import User
from users.services import issue_tokens


class AdminUsersTestCase(APITestCase):
    list_url = reverse('users:admin-list')

    def setUp(self):
        self.admin = User.objects.create_user(email='admin@ukma.edu.ua', role=User.Role.ADMIN)
        self.student = User.objects.create_user(email='student@ukma.edu.ua', first_name='Іван', last_name='Петренко')
        self.client.force_authenticate(self.admin)

    def detail_url(self, user):
        return reverse('users:admin-detail', args=[user.id])


class AdminAccessTests(AdminUsersTestCase):
    def test_guest_is_rejected(self):
        self.client.force_authenticate(None)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_student_is_forbidden(self):
        self.client.force_authenticate(self.student)

        for request in (
            lambda: self.client.get(self.list_url),
            lambda: self.client.get(self.detail_url(self.admin)),
            lambda: self.client.patch(self.detail_url(self.admin), {'is_active': False}),
        ):
            with self.subTest():
                self.assertEqual(request().status_code, status.HTTP_403_FORBIDDEN)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_superuser_has_access_even_with_user_role(self):
        root = User.objects.create_superuser(email='root@ukma.edu.ua', password='x')
        User.objects.filter(pk=root.pk).update(role=User.Role.USER)
        root.refresh_from_db()
        self.client.force_authenticate(root)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)


class AdminListTests(AdminUsersTestCase):
    def test_lists_users_with_private_fields_and_pagination(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 2)
        row = next(item for item in response.data['results'] if item['id'] == self.student.id)
        self.assertEqual(row['email'], 'student@ukma.edu.ua')
        self.assertIn('is_active', row)
        self.assertNotIn('password', row)
        self.assertNotIn('microsoft_oid', row)

    def test_search_by_name_or_email(self):
        for query in ('Петренко', 'student@'):
            with self.subTest(query=query):
                response = self.client.get(self.list_url, {'search': query})

                self.assertEqual([item['id'] for item in response.data['results']], [self.student.id])

    def test_filter_blocked(self):
        self.student.is_active = False
        self.student.save()

        blocked = self.client.get(self.list_url, {'is_active': 'false'})
        active = self.client.get(self.list_url, {'is_active': 'true'})

        self.assertEqual([item['id'] for item in blocked.data['results']], [self.student.id])
        self.assertEqual([item['id'] for item in active.data['results']], [self.admin.id])


class AdminUpdateTests(AdminUsersTestCase):
    def test_block_signs_user_out_everywhere(self):
        refresh = issue_tokens(self.student)['refresh']

        response = self.client.patch(self.detail_url(self.student), {'is_active': False})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['is_active'])
        self.assertTrue(OutstandingToken.objects.filter(user=self.student, blacklistedtoken__isnull=False).exists())
        self.assertFalse(OutstandingToken.objects.filter(user=self.student, blacklistedtoken__isnull=True).exists())

        self.client.force_authenticate(None)
        refreshed = self.client.post(reverse('users:token-refresh'), {'refresh': refresh})
        self.assertEqual(refreshed.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_old_session_stays_dead_after_unblock(self):
        refresh = issue_tokens(self.student)['refresh']
        self.client.patch(self.detail_url(self.student), {'is_active': False})

        self.client.patch(self.detail_url(self.student), {'is_active': True})

        self.student.refresh_from_db()
        self.assertTrue(self.student.is_active)
        self.client.force_authenticate(None)
        refreshed = self.client.post(reverse('users:token-refresh'), {'refresh': refresh})
        self.assertEqual(refreshed.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_blocked_user_access_token_stops_working(self):
        access = issue_tokens(self.student)['access']
        self.client.patch(self.detail_url(self.student), {'is_active': False})

        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        response = self.client.get(reverse('users:me'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_promote_and_demote(self):
        promoted = self.client.patch(self.detail_url(self.student), {'role': 'admin'})
        self.assertEqual(promoted.data['role'], User.Role.ADMIN)

        demoted = self.client.patch(self.detail_url(self.student), {'role': 'user'})
        self.assertEqual(demoted.data['role'], User.Role.USER)

    def test_unknown_role_is_rejected(self):
        response = self.client.patch(self.detail_url(self.student), {'role': 'moderator'})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_fields_are_read_only(self):
        self.client.patch(self.detail_url(self.student), {'email': 'evil@ukma.edu.ua', 'is_superuser': True})

        self.student.refresh_from_db()
        self.assertEqual(self.student.email, 'student@ukma.edu.ua')
        self.assertFalse(self.student.is_superuser)

    def test_admin_cannot_block_or_demote_self(self):
        for change in ({'is_active': False}, {'role': 'user'}):
            with self.subTest(change=change):
                response = self.client.patch(self.detail_url(self.admin), change)

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.role, User.Role.ADMIN)

    def test_superuser_cannot_be_changed_from_api(self):
        root = User.objects.create_superuser(email='root@ukma.edu.ua', password='x')

        response = self.client.patch(self.detail_url(root), {'is_active': False})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        root.refresh_from_db()
        self.assertTrue(root.is_active)
