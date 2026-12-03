from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

from users.avatars import avatar_upload_to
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

    avatar = models.ImageField('аватар', upload_to=avatar_upload_to, blank=True)
    phone = models.CharField(
        'телефон', max_length=20, blank=True,
        validators=[RegexValidator(r'^\+?[0-9 ()-]{7,20}$')],
    )
    discord = models.CharField(
        'Discord', max_length=32, blank=True,
        validators=[RegexValidator(r'^(?!.*\.\.)[a-z0-9_.]{2,32}$')],
    )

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
