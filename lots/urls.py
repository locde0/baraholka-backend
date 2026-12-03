from django.urls import path, include
from rest_framework.routers import DefaultRouter
from lots.views import LotViewSet

router = DefaultRouter()
router.register(r"lots", LotViewSet, basename="lot")

urlpatterns = [
    path("", include(router.urls))
]
