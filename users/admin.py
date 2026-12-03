from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm

from users.models import User


class UserCreationAdminForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ('email',)


class UserChangeAdminForm(UserChangeForm):
    class Meta:
        model = User
        fields = '__all__'


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm

    list_display = ('email', 'first_name', 'last_name', 'role', 'is_email_verified', 'is_active', 'date_joined')
    list_filter = ('role', 'is_email_verified', 'is_active', 'is_staff')
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('-date_joined',)
    readonly_fields = ('id', 'microsoft_oid', 'date_joined', 'last_login')

    fieldsets = (
        (None, {'fields': ('id', 'email', 'microsoft_oid', 'password')}),
        ('Особисті дані', {'fields': ('first_name', 'last_name', 'avatar', 'phone', 'discord')}),
        ('Доступ', {'fields': ('role', 'is_email_verified', 'is_active', 'is_staff', 'is_superuser',
                               'groups', 'user_permissions')}),
        ('Дати', {'fields': ('date_joined', 'last_login')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'first_name', 'last_name', 'password1', 'password2'),
        }),
    )
