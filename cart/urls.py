from django.urls import path, include
from rest_framework.routers import DefaultRouter
from cart.views import CartItemViewSet

router = DefaultRouter()
router.register(r"cart", CartItemViewSet, basename="cart-item")

urlpatterns = [
    path("", include(router.urls))
]
