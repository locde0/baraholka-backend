from django.db.models import Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from orders import services
from orders.models import Order
from orders.serializers import AttentionSerializer, CheckoutSerializer, OrderCreateSerializer, OrderSerializer
from users.serializers import ErrorSerializer

ERRORS = {400: ErrorSerializer, 403: ErrorSerializer, 404: ErrorSerializer}


class OrderPagination(PageNumberPagination):
    page_size = 20


class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = OrderSerializer
    pagination_class = OrderPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()
        user = self.request.user
        orders = Order.objects.select_related("lot__user", "buyer")
        role = self.request.query_params.get("role")
        if role == "buyer":
            orders = orders.filter(buyer=user)
        elif role == "seller":
            orders = orders.filter(lot__user=user)
        else:
            orders = orders.filter(Q(buyer=user) | Q(lot__user=user))
        status_param = self.request.query_params.get("status")
        if status_param:
            orders = orders.filter(status=status_param)
        return orders

    def respond(self, run, *args, success_status=status.HTTP_200_OK):
        try:
            order = run(*args)
        except services.OrderForbidden as error:
            return Response({"detail": str(error), "code": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        except services.OrderError as error:
            return Response({"detail": str(error), "code": "order_unavailable"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(order).data, status=success_status)

    @extend_schema(
        parameters=[
            OpenApiParameter("role", OpenApiTypes.STR, enum=["buyer", "seller"]),
            OpenApiParameter("status", OpenApiTypes.STR, enum=[choice for choice, _ in Order.Status.choices]),
        ],
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="Купити лот", description="Бронює лот і створює замовлення.",
                   request=OrderCreateSerializer, responses={201: OrderSerializer, **ERRORS})
    def create(self, request):
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self.respond(services.create_order, request.user, serializer.validated_data["lot_id"],
                            success_status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: CheckoutSerializer})
    @action(detail=False, methods=["post"])
    def checkout(self, request):
        orders, failed = services.checkout(request.user)
        data = {"orders": orders, "failed": failed}
        return Response(CheckoutSerializer(data, context=self.get_serializer_context()).data)

    @extend_schema(responses=AttentionSerializer)
    @action(detail=False, methods=["get"])
    def attention(self, request):
        data = {
            "to_confirm": Order.objects.filter(lot__user=request.user, status=Order.Status.PENDING).count(),
            "to_receive": Order.objects.filter(buyer=request.user, status=Order.Status.CONFIRMED).count(),
        }
        return Response(AttentionSerializer(data).data)

    @extend_schema(request=None, responses={200: OrderSerializer, **ERRORS})
    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        return self.respond(services.confirm_order, self.get_object(), request.user)

    @extend_schema(request=None, responses={200: OrderSerializer, **ERRORS})
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self.respond(services.complete_order, self.get_object(), request.user)

    @extend_schema(request=None, responses={200: OrderSerializer, **ERRORS})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self.respond(services.cancel_order, self.get_object(), request.user)
