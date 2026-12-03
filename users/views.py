from django.conf import settings
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from users import services
from users.serializers import MicrosoftLoginSerializer, UserSerializer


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
