from access_control.models import (
    Role,
    AccessPermission,
    PlatformUserRole,
    MembershipRole,
)

def user_has_platform_permission(user, permission_code):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    permission_exists = AccessPermission.objects.filter(
        code=permission_code,
        scope=AccessPermission.Scope.PLATFORM,
        is_active=True,
    ).exists()
    if not permission_exists:
        return False
    if is_iwacu_super_admin(user):
        return True
    return PlatformUserRole.objects.filter(
        user=user,
        is_active=True,
        role__is_active=True,
        role__scope=Role.Scope.PLATFORM,
        role__supermarket__isnull=True,
        role__permission_assignments__permission__code=permission_code,
        role__permission_assignments__permission__scope=(
            AccessPermission.Scope.PLATFORM
        ),
        role__permission_assignments__permission__is_active=True,
    ).exists()

def membership_has_permission(membership, permission_code):
    if membership is None:
        return False
    if not membership.user.is_active:
        return False
    if membership.supermarket.status != 'active':
        return False
    return MembershipRole.objects.filter(
        membership=membership,
        membership__status='active',
        is_active=True,
        role__is_active=True,
        role__scope=Role.Scope.SUPERMARKET,
        role__supermarket_id=membership.supermarket_id,
        role__permission_assignments__permission__code=permission_code,
        role__permission_assignments__permission__scope=(
            AccessPermission.Scope.SUPERMARKET
        ),
        role__permission_assignments__permission__is_active=True,
    ).exists()

def is_iwacu_super_admin(user):
    if not user or not user.is_authenticated:
        return False
    if not user.is_active:
        return False
    return PlatformUserRole.objects.filter(
        user=user,
        is_active=True,
        role__code='super-admin',
        role__scope=Role.Scope.PLATFORM,
        role__supermarket__isnull=True,
        role__is_active=True,
    ).exists()