from django.contrib import admin

from lots.models import Lot


@admin.register(Lot)
class LotAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "user", "price", "condition", "status"]
    list_filter = ["status", "condition"]
    search_fields = ["title", "description", "user__email"]
    list_select_related = ["user"]
    raw_id_fields = ["user"]
