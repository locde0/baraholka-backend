from django.contrib import admin

from cart.models import CartItem


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "lot"]
    search_fields = ["user__email", "lot__title"]
    list_select_related = ["user", "lot"]
    raw_id_fields = ["user", "lot"]
