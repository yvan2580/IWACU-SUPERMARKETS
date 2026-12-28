from rest_framework.permissions import BasePermission, SAFE_METHODS
from supermarkets.models import TenantMembership
from access_control.permissions import user_has_platform_permission, membership_has_permission, is_iwacu_super_admin


def selected_membership(request):
    membership_id = request.headers.get("X-Supermarket-Membership") or request.query_params.get("membership")
    supermarket_id = request.headers.get("X-Supermarket-ID") or request.query_params.get("supermarket")
    qs = TenantMembership.objects.filter(user=request.user, status=TenantMembership.Status.ACTIVE)
    if membership_id:
        return qs.filter(pk=membership_id).select_related("supermarket", "user").first()
    if supermarket_id:
        return qs.filter(supermarket_id=supermarket_id).select_related("supermarket", "user").first()
    # A user with exactly one active supermarket membership can use it as the
    # unambiguous default. Users with multiple memberships must select one.
    if qs.count() == 1:
        return qs.select_related("supermarket", "user").first()
    return None


class HasPlatformPermission(BasePermission):
    def has_permission(self, request, view):
        code = getattr(view, "required_platform_permission", None)
        if not code:
            return False
        return user_has_platform_permission(request.user, code)


class HasSupermarketPermission(BasePermission):
    def has_permission(self, request, view):
        code = getattr(view, "required_supermarket_permission", None)
        if not code or not request.user or not request.user.is_authenticated:
            return False
        membership = selected_membership(request)
        if membership is None:
            return False
        request.supermarket_membership = membership
        return membership_has_permission(membership, code)


class IsCustomerOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)
