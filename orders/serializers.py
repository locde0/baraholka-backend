from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from lots.serializers import LotSerializer
from orders.models import Order
from users.models import User
from users.serializers import PublicUserSerializer

CONTACTS_VISIBLE = [Order.Status.CONFIRMED, Order.Status.COMPLETED]


class ContactsSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["email", "phone", "discord"]


class OrderSerializer(serializers.ModelSerializer):
    lot = LotSerializer(read_only=True)
    buyer = PublicUserSerializer(read_only=True)
    seller = PublicUserSerializer(read_only=True)
    contacts = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["id", "lot", "buyer", "seller", "price", "status", "cancelled_by", "contacts", "created_at", "updated_at"]
        read_only_fields = fields

    @extend_schema_field(ContactsSerializer(allow_null=True))
    def get_contacts(self, order):
        if order.status not in CONTACTS_VISIBLE:
            return None
        user = self.context["request"].user
        other = order.seller if user.id == order.buyer_id else order.buyer
        return ContactsSerializer(other).data


class OrderCreateSerializer(serializers.Serializer):
    lot_id = serializers.IntegerField()


class CheckoutFailureSerializer(serializers.Serializer):
    lot_id = serializers.IntegerField()
    detail = serializers.CharField()


class CheckoutSerializer(serializers.Serializer):
    orders = OrderSerializer(many=True)
    failed = CheckoutFailureSerializer(many=True)
