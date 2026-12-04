from rest_framework import serializers

from lots.models import Lot
from lots.serializers import LotSerializer

from cart.models import CartItem


class CartItemSerializer(serializers.ModelSerializer):
    lot_details = LotSerializer(source="lot", read_only=True)
    lot_id = serializers.PrimaryKeyRelatedField(
        queryset=Lot.objects.filter(user__is_active=True),
        source="lot",
        write_only=True,
    )

    class Meta:
        model = CartItem
        fields = ["id", "lot_id", "lot_details"]
        read_only_fields = ["id"]

    def validate_lot_id(self, lot):
        user = self.context["request"].user

        if lot.user == user:
            raise serializers.ValidationError("Ви не можете додати власний лот до кошика")

        if lot.status != Lot.Status.ACTIVE:
            raise serializers.ValidationError("Цей лот недоступний для покупки (вже проданий або зарезервований)")

        if CartItem.objects.filter(user=user, lot=lot).exists():
            raise serializers.ValidationError("Цей лот вже є у вашому кошику")

        return lot
