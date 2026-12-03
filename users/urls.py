from django.urls import path
from rest_framework_simplejwt.views import TokenBlacklistView, TokenRefreshView

from users.views import LoginView, MeView

app_name = 'users'

urlpatterns = [
    path('auth/token/', LoginView.as_view(), name='token'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('auth/logout/', TokenBlacklistView.as_view(), name='logout'),
    path('users/me/', MeView.as_view(), name='me'),
]
