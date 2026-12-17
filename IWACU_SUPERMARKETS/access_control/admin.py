from django.contrib import admin
from access_control.models import Role, AccessPermission, RolePermission, MembershipRole, PlatformUserRole


class RolePermissionInline(admin.TabularInline):
    model = RolePermission
    extra = 0


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "scope", "supermarket", "is_system_role", "is_active")
    list_filter = ("scope", "is_system_role", "is_active")
    search_fields = ("name", "code", "supermarket__business_name")
    inlines = [RolePermissionInline]


@admin.register(AccessPermission)
class AccessPermissionAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "module", "scope", "is_active")
    list_filter = ("scope", "module", "is_active")
    search_fields = ("code", "name")


admin.site.register([RolePermission, MembershipRole, PlatformUserRole])
