from django.db import IntegrityError
from django.test import TestCase

from users.models import User


class UserManagerTests(TestCase):
    def test_create_user_normalizes_email_and_hashes_password(self):
        user = User.objects.create_user(email='  Ivan.Petrenko@UKMA.edu.ua ', password='StrongPass123!')

        self.assertEqual(user.email, 'ivan.petrenko@ukma.edu.ua')
        self.assertNotEqual(user.password, 'StrongPass123!')
        self.assertTrue(user.check_password('StrongPass123!'))

    def test_create_user_defaults(self):
        user = User.objects.create_user(email='user@ukma.edu.ua', password='StrongPass123!')

        self.assertEqual(user.role, User.Role.USER)
        self.assertFalse(user.is_email_verified)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_admin)

    def test_create_user_without_email_fails(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email='', password='StrongPass123!')

    def test_create_superuser_is_verified_admin(self):
        admin = User.objects.create_superuser(email='admin@ukma.edu.ua', password='StrongPass123!')

        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_email_verified)
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.is_admin)

    def test_email_is_unique_regardless_of_case(self):
        User.objects.create_user(email='same@ukma.edu.ua', password='StrongPass123!')

        with self.assertRaises(IntegrityError):
            User.objects.create_user(email='SAME@ukma.edu.ua', password='StrongPass123!')
