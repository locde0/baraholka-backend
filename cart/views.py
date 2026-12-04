from django.db.models import Sum

from rest_framework import viewsets, permissions, mixins, status
from rest_framework.response import Response
from rest_framework.decorators import action

from drf_spectacular.utils import extend_schema

from lots.models import Lot

from cart.models import CartItem
from cart.serializers import CartItemSerializer


class CartItemViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = CartItemSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            CartItem.objects.filter(user=self.request.user)
            .select_related("lot", "lot__user")
            .order_by("-id")
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(
        responses={
            200: {
                "type": "object",
                "properties": {
                    "deleted": {"type": "integer"},
                    "detail": {"type": "string"}
                }
            }
        }
    )
    @action(detail=False, methods=["delete"], url_path="clear")
    def clear_cart(self, request):
        deleted_count, _ = self.get_queryset().delete()
        return Response(
            {"deleted": deleted_count, "detail": "Кошик очищено"},
            status=status.HTTP_200_OK
        )

    @extend_schema(
        responses={
            200: {
                "type": "object",
                "properties": {
                    "items_count": {"type": "integer"},
                    "total_price": {"type": "number"}
                }
            }
        }
    )
    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        qs = self.get_queryset()
        available = qs.filter(lot__status=Lot.Status.ACTIVE, lot__user__is_active=True)
        total = available.aggregate(total_price=Sum("lot__price"))["total_price"] or 0
        return Response(
            {
                "items_count": qs.count(),
                "total_price": total
            }
        )
