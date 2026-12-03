from rest_framework import exceptions, serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from users.models import User


class EmailNotVerified(exceptions.AuthenticationFailed):
    default_detail = 'Email не підтверджено.'
    default_code = 'email_not_verified'


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        if not self.user.is_email_verified:
            raise EmailNotVerified()
        return data

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['role'] = user.role
        return token


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'role', 'is_email_verified', 'date_joined')
        read_only_fields = ('id', 'email', 'role', 'is_email_verified', 'date_joined')
