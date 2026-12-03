from functools import cache

import jwt
from django.conf import settings
from django.utils import timezone
from django.db import transaction
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from users.managers import UserManager
from users.models import User

MICROSOFT_LOGIN_URL = 'https://login.microsoftonline.com'


class MicrosoftAuthError(Exception):
    """The token did not pass verification."""


class MicrosoftAuthNotConfigured(MicrosoftAuthError):
    """MICROSOFT_CLIENT_ID or MICROSOFT_TENANT_ID is not set."""


class EmailDomainNotAllowed(MicrosoftAuthError):
    """The account is not from an allowed domain."""


class UserBlocked(MicrosoftAuthError):
    """The administrator has blocked the user."""


def is_allowed_email_domain(email: str) -> bool:
    return email.rsplit('@', 1)[-1] in settings.ALLOWED_EMAIL_DOMAINS


@cache
def get_jwks_client(tenant_id: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f'{MICROSOFT_LOGIN_URL}/{tenant_id}/discovery/v2.0/keys', lifespan=3600)


def verify_id_token(id_token: str) -> dict:
    client_id = settings.MICROSOFT_CLIENT_ID
    tenant_id = settings.MICROSOFT_TENANT_ID
    if not client_id or not tenant_id:
        raise MicrosoftAuthNotConfigured

    try:
        signing_key = get_jwks_client(tenant_id).get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=['RS256'],
            audience=client_id,
            issuer=f'{MICROSOFT_LOGIN_URL}/{tenant_id}/v2.0',
            options={'require': ['exp', 'iat', 'aud', 'iss', 'oid', 'tid']},
            leeway=30,
        )
    except jwt.PyJWTError as error:
        raise MicrosoftAuthError(str(error)) from error

    if claims['tid'] != tenant_id:
        raise MicrosoftAuthError('Token issued by a different tenant')
    return claims


def split_name(claims: dict) -> tuple[str, str]:
    first_name = claims.get('given_name', '')
    last_name = claims.get('family_name', '')
    if first_name or last_name:
        return first_name, last_name

    parts = claims.get('name', '').split()
    if len(parts) == 1:
        return parts[0], ''
    if len(parts) >= 2:
        return parts[1], parts[0]

    return '', ''


@transaction.atomic
def login_with_microsoft(id_token: str) -> User:
    claims = verify_id_token(id_token)

    email = UserManager.normalize_email(claims.get('email') or claims.get('preferred_username'))
    if not is_allowed_email_domain(email):
        raise EmailDomainNotAllowed

    oid = claims['oid']
    user = User.objects.select_for_update().filter(microsoft_oid=oid).first()
    if user is None:
        user = User.objects.select_for_update().filter(email=email).first()

    if user is None:
        first_name, last_name = split_name(claims)
        user = User(email=email, first_name=first_name, last_name=last_name)
        user.set_unusable_password()

    if not user.is_active:
        raise UserBlocked

    user.microsoft_oid = oid
    user.is_email_verified = True
    user.last_login = timezone.now()
    user.save()
    return user


def issue_tokens(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    refresh['role'] = user.role
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


def revoke_sessions(user: User) -> None:
    """
    Blacklist every refresh token of the user, so all their devices are signed out.

    A blocked user is already refused on the next request (JWT auth checks is_active), but without this
    the old sessions would come back to life after unblocking.
    """
    for token in OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True):
        BlacklistedToken.objects.get_or_create(token=token)


@transaction.atomic
def update_user_by_admin(user: User, *, is_active: bool | None = None, role: str | None = None) -> User:
    fields = []
    if role is not None and role != user.role:
        user.role = role
        fields.append('role')
    if is_active is not None and is_active != user.is_active:
        user.is_active = is_active
        fields.append('is_active')
        if not is_active:
            revoke_sessions(user)
    if fields:
        user.save(update_fields=fields)
    return user
