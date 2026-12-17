from django.contrib import admin
from supermarkets.models import Supermarket, Branch, TenantMembership, Department, JobPosition, Employee, EmployeeBranchAssignment


class BranchInline(admin.TabularInline):
    model = Branch
    extra = 0


@admin.register(Supermarket)
class SupermarketAdmin(admin.ModelAdmin):
    list_display = ("business_name", "slug", "status", "default_currency", "created_at")
    list_filter = ("status", "default_currency")
    search_fields = ("business_name", "legal_name", "registration_number")
    prepopulated_fields = {"slug": ("business_name",)}


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("branch_name", "supermarket", "branch_code", "district", "status", "is_headquarters")
    list_filter = ("status", "province", "district")
    search_fields = ("branch_name", "branch_code", "supermarket__business_name")


@admin.register(TenantMembership)
class TenantMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "supermarket", "status", "joined_at")
    list_filter = ("status",)
    search_fields = ("user__email", "supermarket__business_name")


admin.site.register([Department, JobPosition, Employee, EmployeeBranchAssignment])
