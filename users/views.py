from django.conf import settings
from rest_framework import filters, generics, permissions, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from users import services
from users.avatars import process_avatar
from users.models import User
from users.permissions import IsAdmin
from users.serializers import (
    AdminUserSerializer,
    AvatarSerializer,
    MicrosoftLoginSerializer,
    PublicUserSerializer,
    UserSerializer,
)


class PublicAuthView(APIView):
    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()


class MicrosoftConfigView(PublicAuthView):
    def get(self, request):
        if not settings.MICROSOFT_CLIENT_ID or not settings.MICROSOFT_TENANT_ID:
            return Response(
                {'detail': 'Вхід через Microsoft не налаштовано.', 'code': 'microsoft_not_configured'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({'client_id': settings.MICROSOFT_CLIENT_ID, 'tenant_id': settings.MICROSOFT_TENANT_ID})


class MicrosoftLoginView(PublicAuthView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = 'auth_microsoft'

    def post(self, request):
        serializer = MicrosoftLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = services.login_with_microsoft(serializer.validated_data['id_token'])
        except services.MicrosoftAuthNotConfigured:
            return self.error('Вхід через Microsoft не налаштовано.', 'microsoft_not_configured',
                              status.HTTP_503_SERVICE_UNAVAILABLE)
        except services.EmailDomainNotAllowed:
            return self.error('Вхід доступний лише з університетським акаунтом.', 'domain_not_allowed',
                              status.HTTP_403_FORBIDDEN)
        except services.UserBlocked:
            return self.error('Акаунт заблоковано.', 'user_blocked', status.HTTP_403_FORBIDDEN)
        except services.MicrosoftAuthError:
            return self.error('Не вдалося підтвердити вхід через Microsoft.', 'invalid_token',
                              status.HTTP_401_UNAUTHORIZED)

        return Response(services.issue_tokens(user))

    @staticmethod
    def error(detail, code, http_status):
        return Response({'detail': detail, 'code': code}, status=http_status)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = (permissions.IsAuthenticated,)
    http_method_names = ('get', 'patch')

    def get_object(self):
        return self.request.user


class PublicUserView(generics.RetrieveAPIView):
    serializer_class = PublicUserSerializer
    permission_classes = (permissions.IsAuthenticated,)
    queryset = User.objects.filter(is_active=True)


class AvatarView(APIView):
    permission_classes = (permissions.IsAuthenticated,)
    parser_classes = (MultiPartParser,)

    def put(self, request):
        serializer = AvatarSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        old_avatar = user.avatar.name
        user.avatar.save('avatar.webp', process_avatar(serializer.validated_data['avatar']), save=False)
        user.save(update_fields=['avatar'])
        self.delete_file(old_avatar)
        return Response(UserSerializer(user, context={'request': request}).data)

    def delete(self, request):
        user = request.user
        old_avatar = user.avatar.name
        user.avatar = ''
        user.save(update_fields=['avatar'])
        self.delete_file(old_avatar)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @staticmethod
    def delete_file(name):
        if name:
            User._meta.get_field('avatar').storage.delete(name)


class AdminPagination(PageNumberPagination):
    page_size = 20


class AdminUserListView(generics.ListAPIView):
    """GET /admin/users/?search=...&is_active=false"""

    serializer_class = AdminUserSerializer
    permission_classes = (IsAdmin,)
    pagination_class = AdminPagination
    filter_backends = (filters.SearchFilter,)
    search_fields = ('email', 'first_name', 'last_name')

    def get_queryset(self):
        queryset = User.objects.order_by('-date_joined')
        is_active = self.request.query_params.get('is_active')
        if is_active in ('true', 'false'):
            queryset = queryset.filter(is_active=is_active == 'true')
        return queryset


class AdminUserDetailView(generics.RetrieveUpdateAPIView):
    """PATCH {"is_active": false} blocks the user and signs them out everywhere; {"role": "admin"} promotes."""

    serializer_class = AdminUserSerializer
    permission_classes = (IsAdmin,)
    queryset = User.objects.all()
    http_method_names = ('get', 'patch')

    def perform_update(self, serializer):
        services.update_user_by_admin(serializer.instance, **serializer.validated_data)
