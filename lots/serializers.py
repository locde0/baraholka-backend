from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from rest_framework import serializers
from lots.models import Lot

class LotSerializer(serializers.ModelSerializer):
    seller_email = serializers.ReadOnlyField(source="user.email")
    seller_name = serializers.SerializerMethodField()

    class Meta:
        model = Lot
        fields = [
            "id",
            "user",
            "seller_email",
            "seller_name",
            "price",
            "condition",
            "status",
            "description",
            "photos"
        ]
        read_only_fields = ["id", "user"]

    def get_seller_name(self, obj):
        full_name = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return full_name or obj.user.email

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Поле photos має бути списком URL")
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

        allowed_types = ["image/jpeg", "image/png", "image_webp"]
        if file.content_type not in allowed_types:
            raise serializers.ValidationError("Підтримуються дише формати JPEG, PNG та WebP")

        return file
