from django.contrib import admin
from api.models import ApiToken


@admin.register(ApiToken)
class ApiTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "expires_at", "last_used_at", "is_active")
    list_filter = ("is_active",)
    search_fields = ("user__email", "name")
    readonly_fields = ("token_hash", "created_at", "updated_at", "last_used_at")
