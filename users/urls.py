from django.urls import path
from rest_framework_simplejwt.views import TokenBlacklistView, TokenRefreshView

from users.views import (
    AdminUserDetailView,
    AdminUserListView,
    AvatarView,
    MeView,
    MicrosoftConfigView,
    MicrosoftLoginView,
    PublicUserView,
)

app_name = 'users'

urlpatterns = [
    path('auth/microsoft/config/', MicrosoftConfigView.as_view(), name='microsoft-config'),
    path('auth/microsoft/', MicrosoftLoginView.as_view(), name='microsoft-login'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('auth/logout/', TokenBlacklistView.as_view(), name='logout'),
    path('users/me/', MeView.as_view(), name='me'),
    path('users/me/avatar/', AvatarView.as_view(), name='me-avatar'),
    path('users/<int:pk>/', PublicUserView.as_view(), name='detail'),
    path('admin/users/', AdminUserListView.as_view(), name='admin-list'),
    path('admin/users/<int:pk>/', AdminUserDetailView.as_view(), name='admin-detail'),
]
