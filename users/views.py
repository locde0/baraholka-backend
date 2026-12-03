from django.conf import settings
from drf_spectacular.utils import OpenApiResponse, extend_schema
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
    ErrorSerializer,
    MicrosoftConfigSerializer,
    MicrosoftLoginSerializer,
    PublicUserSerializer,
    TokenPairSerializer,
    UserSerializer,
)


def error_response(detail, code, http_status):
    return Response(ErrorSerializer({'detail': detail, 'code': code}).data, status=http_status)


class PublicAuthView(APIView):
    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()


class MicrosoftConfigView(PublicAuthView):
    @extend_schema(
        summary='Налаштування входу через Microsoft',
        description='Ідентифікатори застосунку Entra ID для MSAL на фронтенді. Вони не секретні.',
        responses={
            200: MicrosoftConfigSerializer,
            503: OpenApiResponse(ErrorSerializer, description='Вхід через Microsoft не налаштовано'),
        },
    )
    def get(self, request):
        if not settings.MICROSOFT_CLIENT_ID or not settings.MICROSOFT_TENANT_ID:
            return error_response('Вхід через Microsoft не налаштовано.', 'microsoft_not_configured',
                                  status.HTTP_503_SERVICE_UNAVAILABLE)
        config = {'client_id': settings.MICROSOFT_CLIENT_ID, 'tenant_id': settings.MICROSOFT_TENANT_ID}
        return Response(MicrosoftConfigSerializer(config).data)


class MicrosoftLoginView(PublicAuthView):
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = 'auth_microsoft'

    @extend_schema(
        request=MicrosoftLoginSerializer,
        responses={
            200: TokenPairSerializer,
            401: OpenApiResponse(ErrorSerializer),
            403: OpenApiResponse(ErrorSerializer),
            503: OpenApiResponse(ErrorSerializer),
        },
    )
    def post(self, request):
        serializer = MicrosoftLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = services.login_with_microsoft(serializer.validated_data['id_token'])
        except services.MicrosoftAuthNotConfigured:
            return error_response('Вхід через Microsoft не налаштовано.', 'microsoft_not_configured',
                                  status.HTTP_503_SERVICE_UNAVAILABLE)
        except services.EmailDomainNotAllowed:
            return error_response('Вхід доступний лише з університетським акаунтом.', 'domain_not_allowed',
                                  status.HTTP_403_FORBIDDEN)
        except services.UserBlocked:
            return error_response('Акаунт заблоковано.', 'user_blocked', status.HTTP_403_FORBIDDEN)
        except services.MicrosoftAuthError:
            return error_response('Не вдалося підтвердити вхід через Microsoft.', 'invalid_token',
                                  status.HTTP_401_UNAUTHORIZED)

        return Response(TokenPairSerializer(services.issue_tokens(user)).data)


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

    @extend_schema(
        request={'multipart/form-data': AvatarSerializer},
        responses={200: UserSerializer},
    )
    def put(self, request):
        serializer = AvatarSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        old_avatar = user.avatar.name
        user.avatar.save('avatar.webp', process_avatar(serializer.validated_data['avatar']), save=False)
        user.save(update_fields=['avatar'])
        self.delete_file(old_avatar)
        return Response(UserSerializer(user, context={'request': request}).data)

    @extend_schema(summary='Прибрати аватар', responses={204: None})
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
    serializer_class = AdminUserSerializer
    permission_classes = (IsAdmin,)
    queryset = User.objects.all()
    http_method_names = ('get', 'patch')

    def perform_update(self, serializer):
        services.update_user_by_admin(serializer.instance, **serializer.validated_data)
