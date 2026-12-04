from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.storage import default_storage
from django.core.validators import URLValidator
from rest_framework import serializers
from lots.models import Lot
from users.serializers import PublicUserSerializer


def fresh_photo_url(url):
    path = urlparse(url).path.removeprefix(settings.MEDIA_URL).lstrip("/")
    if path.startswith("lots/"):
        return default_storage.url(path)
    return url


class LotSerializer(serializers.ModelSerializer):
    seller = PublicUserSerializer(source="user", read_only=True)
    seller_name = serializers.SerializerMethodField()

    class Meta:
        model = Lot
        fields = [
            "id",
            "user",
            "seller",
            "seller_name",
            "price",
            "condition",
            "status",
            "title",
            "description",
            "photos"
        ]
        read_only_fields = ["id", "user"]

    def get_seller_name(self, obj):
        full_name = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return full_name or obj.user.email

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["photos"] = [fresh_photo_url(url) for url in data["photos"]]
        return data

    def validate(self, attrs):
        if self.instance and self.instance.status in (Lot.Status.RESERVED, Lot.Status.SOLD):
            raise serializers.ValidationError("Заброньований або проданий лот не можна змінювати")
        return attrs

    def validate_status(self, value):
        if value not in (Lot.Status.ACTIVE, Lot.Status.ARCHIVED):
            raise serializers.ValidationError("Бронь і продаж змінюються лише через замовлення")
        return value

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Ціна не може бути від'ємною")
        return value

    def validate_photos(self, value):
        if len(value) > 10:
            raise serializers.ValidationError("Можна прикріпити не більше 10 фотографій")

        url_validator = URLValidator(schemes=["http", "https"])
        for url in value:
            if not isinstance(url, str):
                raise serializers.ValidationError("Кожен елемент у photos має бути рядком")

            try:
                url_validator(url)
            except DjangoValidationError:
                raise serializers.ValidationError(f"Некоректний URL зображення: {url}")

        return value

class PhotoUploadSerializer(serializers.Serializer):
    image = serializers.ImageField()

    def validate_image(self, file):
        max_size = 5 * 1024 * 1024
        if file.size > max_size:
            raise serializers.ValidationError("Розмір файлу не повинен перевищувати 5 МБ")

        allowed_types = ["image/jpeg", "image/png", "image/webp"]
        if file.content_type not in allowed_types:
            raise serializers.ValidationError("Підтримуються лише формати JPEG, PNG та WebP")

        return file
