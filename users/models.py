from django.contrib.auth.models import AbstractUser
from django.db import models

from users.managers import UserManager


class User(AbstractUser):
    class Role(models.TextChoices):
        USER = 'user', 'Користувач'
        ADMIN = 'admin', 'Адміністратор'

    username = None
    email = models.EmailField('email', unique=True)
    role = models.CharField('роль', max_length=16, choices=Role.choices, default=Role.USER)
    is_email_verified = models.BooleanField('email підтверджено', default=False)
    microsoft_oid = models.CharField('Microsoft ID', max_length=64, unique=True, null=True, blank=True, editable=False)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    objects = UserManager()

    class Meta:
        verbose_name = 'користувач'
        verbose_name_plural = 'користувачі'
        ordering = ['-date_joined']

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = UserManager.normalize_email(self.email)
        super().save(*args, **kwargs)

    @property
    def is_admin(self):
        return self.is_superuser or self.role == self.Role.ADMIN
