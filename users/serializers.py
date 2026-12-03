from rest_framework import serializers

from users.avatars import AVATAR_MAX_UPLOAD_SIZE
from users.models import User


class MicrosoftLoginSerializer(serializers.Serializer):
    id_token = serializers.CharField(max_length=10000, trim_whitespace=True)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'first_name', 'last_name', 'avatar', 'phone', 'discord', 'role', 'date_joined')
        read_only_fields = ('id', 'email', 'avatar', 'role', 'date_joined')

    def to_internal_value(self, data):
        if isinstance(data.get('discord'), str):
            data = data.copy()
            data['discord'] = data['discord'].strip().removeprefix('@').lower()
        return super().to_internal_value(data)


class PublicUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'first_name', 'last_name', 'avatar', 'date_joined')
        read_only_fields = fields


class AvatarSerializer(serializers.Serializer):
    avatar = serializers.ImageField()

    def validate_avatar(self, avatar):
        if avatar.size > AVATAR_MAX_UPLOAD_SIZE:
            raise serializers.ValidationError('Фото завелике: максимум 5 МБ.')
        return avatar
