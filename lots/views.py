import os
import uuid

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q

from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework import viewsets, permissions, filters, status
from rest_framework.pagination import PageNumberPagination

from drf_spectacular.utils import extend_schema

from lots.models import Lot
from lots.serializers import LotSerializer, PhotoUploadSerializer
from lots.permissions import IsOwnerOrReadOnly


class LotPagination(PageNumberPagination):
    page_size = 20


class LotViewSet(viewsets.ModelViewSet):
    queryset = Lot.objects.select_related("user").filter(user__is_active=True)
    serializer_class = LotSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    pagination_class = LotPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["title", "description"]
    ordering_fields = ["price", "id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        archived_by_others = Q(status=Lot.Status.ARCHIVED) & ~Q(user_id=self.request.user.id)
        queryset = queryset.exclude(archived_by_others)
        status_param = self.request.query_params.get("status")
        condition_param = self.request.query_params.get("condition")
        user_id = self.request.query_params.get("user_id")

        if status_param:
            queryset = queryset.filter(status=status_param)
        elif self.action == "list" and not user_id:
            queryset = queryset.filter(status=Lot.Status.ACTIVE)

        if condition_param:
            queryset = queryset.filter(condition=condition_param)

        if user_id:
            queryset = queryset.filter(user_id=user_id)

        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        with transaction.atomic():
            current = Lot.objects.select_for_update().get(pk=serializer.instance.pk)
            if current.status != serializer.instance.status:
                raise ValidationError({"detail": "Лот щойно змінився, онови сторінку"})
            serializer.save()

    def perform_destroy(self, instance):
        if instance.orders.exists():
            raise ValidationError({"detail": "Лот із замовленнями не можна видалити, його можна заархівувати"})
        instance.delete()

    @extend_schema(
        request=PhotoUploadSerializer,
        responses={
            201: {
                "type": "object", 
                "properties": {
                    "url": {
                        "type": "string", 
                        "format": "uri"
                    }
                }
            }
        },
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="upload-photo",
        permission_classes=[permissions.IsAuthenticated]
    )
    def upload_photo(self, request):
        serializer = PhotoUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        image = serializer.validated_data["image"]
        ext = os.path.splitext(image.name)[1].lower()
        filename = f"lots/{request.user.id}/{uuid.uuid4().hex}{ext}"

        saved_path = default_storage.save(filename, image)
        file_url = request.build_absolute_uri(default_storage.url(saved_path))

        return Response({"url": file_url}, status=status.HTTP_201_CREATED)
