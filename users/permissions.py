from rest_framework import permissions


class IsAdmin(permissions.BasePermission):
    """Access for the "Адміністратор" role (and superusers). Reusable for any admin endpoint."""

    message = 'Доступно лише адміністраторам.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_admin)
