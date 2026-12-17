from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from access_control.models import (Role, AccessPermission, RolePermission, PlatformUserRole,)
from access_control.permissions import is_iwacu_super_admin
from access_control.models import MembershipRole
from access_control.permissions import membership_has_permission
from supermarkets.models import TenantMembership, Supermarket
from audit.services import record_audit_event

def require_super_admin(actor):
    if not is_iwacu_super_admin(actor):
        raise PermissionDenied(
            "Only the IWACU Super Admin can perform this action."
        )
    
@transaction.atomic
def assign_platform_role(actor, target_user, role):
    require_super_admin(actor)
    if not target_user.is_active:
        raise ValidationError(
            "Cannot assign a role to an inactive user."
        )
    if role.scope != Role.Scope.PLATFORM or role.supermarket_id is not None:
        raise ValidationError(
            "Only platform roles can be assigned here."
        )
    if not role.is_active:
        raise ValidationError(
            "Cannot assign an inactive role."
        )
    if role.code == 'super-admin':
        raise ValidationError(
            "Super Admin assignments require a separate controlled operation."
        )
    assignment, created = PlatformUserRole.objects.get_or_create(
        user=target_user,
        role=role,
        defaults={
            'assigned_by': actor,
            'is_active': True,
        }
    )
    changed = created or not assignment.is_active
    if not created and not assignment.is_active:
        assignment.is_active = True
        assignment.assigned_by = actor
        assignment.full_clean()
        assignment.save()
    if changed:
        record_audit_event(
            actor=actor,
            action='platform.role.assigned',
        scope='platform',
        target=assignment,
            details={
                'target_user_id': str(target_user.pk),
                'target_email': target_user.email,
                'role_code': role.code,
                'role_name': role.name,
            }
        )
    return assignment

@transaction.atomic
def revoke_platform_role(actor, target_user, role):
    require_super_admin(actor)
    if role.scope != Role.Scope.PLATFORM or role.supermarket_id is not None:
        raise ValidationError(
            "Only platform roles can be revoked here."
        )
    if role.code == 'super-admin':
        raise ValidationError(
            "Super Admin privileges require a separate controlled process."
        )
    assignment = PlatformUserRole.objects.filter(
        user=target_user,
        role=role,
        is_active=True,
    ).first()
    if assignment is None:
        return False
    assignment.is_active = False
    assignment.save(update_fields=['is_active', 'updated_at'])
    record_audit_event(
        actor=actor,
        action='platform.role.revoked',
        scope='platform',
        target=assignment,
        details={
            'target_user_id': str(target_user.pk),
            'target_email': target_user.email,
            'role_code': role.code,
            'role_name': role.name,
        }
    )
    return True

@transaction.atomic
def grant_platform_permission(actor, role, permission):
    require_super_admin(actor)
    if role.scope != Role.Scope.PLATFORM or role.supermarket_id is not None:
        raise ValidationError("Invalid platform role.")
    if permission.scope != AccessPermission.Scope.PLATFORM:
        raise ValidationError("Invalid platform permission.")
    if not role.is_active or not permission.is_active:
        raise ValidationError(
            "Inactive roles or permissions cannot be assigned."
        )
    if role.code == 'super-admin':
        raise ValidationError(
            "Super Admin automatically receives all active platform permissions."
        )
    assignment = RolePermission.objects.filter(
        role=role,
        permission=permission
    ).first()
    if assignment:
        return assignment
    assignment = RolePermission(
        role=role,
        permission=permission
    )
    assignment.full_clean()
    assignment.save()
    record_audit_event(
        actor=actor,
        action='platform.permission.granted',
        scope='platform',
        target=assignment,
        details={
            'role_code': role.code,
            'permission_code': permission.code,
        }
    )
    return assignment

@transaction.atomic
def revoke_platform_permission(actor, role, permission):
    require_super_admin(actor)
    if role.scope != Role.Scope.PLATFORM or role.supermarket_id is not None:
        raise ValidationError("Invalid platform role.")
    if role.code == 'super-admin':
        raise ValidationError(
            "Super Admin permissions cannot be individually revoked."
        )
    assignment = RolePermission.objects.filter(
        role=role,
        permission=permission
    ).first()
    if assignment is None:
        return False
    assignment.delete()
    record_audit_event(
        actor=actor,
        action='platform.permission.revoked',
        scope='platform',
        target=assignment,
        details={
            'role_code': role.code,
            'permission_code': permission.code,
        }
    )
    return True

def require_supermarket_role_manager(actor_membership, target_membership, role):
    if actor_membership.status != TenantMembership.Status.ACTIVE:
        raise PermissionDenied("Your supermarket membership is inactive.")
    if not actor_membership.user.is_active:
        raise PermissionDenied("Your account is inactive.")
    if actor_membership.supermarket.status != Supermarket.Status.ACTIVE:
        raise PermissionDenied("This supermarket is not active.")
    if (
        actor_membership.supermarket_id
        != target_membership.supermarket_id
    ):
        raise PermissionDenied(
            "You cannot manage members of another supermarket."
        )
    if (
        role.scope != Role.Scope.SUPERMARKET
        or role.supermarket_id != actor_membership.supermarket_id
    ):
        raise ValidationError(
            "This role does not belong to your supermarket."
        )
    if not membership_has_permission(
        actor_membership,
        'roles.manage'
    ):
        raise PermissionDenied(
            "You do not have permission to manage supermarket roles."
        )
    # Prevent privilege escalation.
    actor_permissions = get_membership_permission_codes(actor_membership)
    target_role_permissions = set(
        role.permissions.filter(
            is_active=True,
            scope=AccessPermission.Scope.SUPERMARKET
        ).values_list('code', flat=True)
    )
    if not target_role_permissions.issubset(actor_permissions):
        raise PermissionDenied(
            "You cannot assign a role with permissions you do not possess."
        )

@transaction.atomic
def assign_membership_role(actor_membership, target_membership, role):
    require_supermarket_role_manager(
        actor_membership,
        target_membership,
        role
    )
    if not target_membership.user.is_active:
        raise ValidationError("Target user is inactive.")
    if target_membership.status != TenantMembership.Status.ACTIVE:
        raise ValidationError("Target membership is inactive.")
    if not role.is_active:
        raise ValidationError("Role is inactive.")
    assignment = MembershipRole.objects.filter(
        membership=target_membership,
        role=role
    ).first()
    if assignment and assignment.is_active:
        return assignment
    if assignment:
        assignment.is_active = True
        assignment.assigned_by = actor_membership.user
        assignment.full_clean()
        assignment.save()
    else:
        assignment = MembershipRole(
            membership=target_membership,
            role=role,
            assigned_by=actor_membership.user,
            is_active=True
        )
        assignment.full_clean()
        assignment.save()
    record_audit_event(
        actor=actor_membership.user,
        action='supermarket.role.assigned',
        scope='supermarket',
        target=assignment,
        supermarket=actor_membership.supermarket,
        details={
            'target_membership_id': str(target_membership.pk),
            'target_email': target_membership.user.email,
            'role_code': role.code,
            'role_name': role.name,
        }
    )
    return assignment


@transaction.atomic
def revoke_membership_role(actor_membership, target_membership, role):
    require_supermarket_role_manager(
        actor_membership,
        target_membership,
        role
    )
    assignment = MembershipRole.objects.select_for_update().filter(
        membership=target_membership,
        role=role,
        is_active=True
    ).first()
    if assignment is None:
        return False
    # Never leave a supermarket without an active owner.
    if role.code == 'owner':
        active_owners = MembershipRole.objects.filter(
            role__supermarket_id=role.supermarket_id,
            role__code='owner',
            role__is_active=True,
            is_active=True,
            membership__status=TenantMembership.Status.ACTIVE,
            membership__user__is_active=True
        ).count()
        if active_owners <= 1:
            raise ValidationError(
                "Cannot revoke the last active supermarket owner."
            )
    assignment.is_active = False
    assignment.save(update_fields=['is_active', 'updated_at'])
    record_audit_event(
        actor=actor_membership.user,
        action='supermarket.role.revoked',
        scope='supermarket',
        target=assignment,
        supermarket=actor_membership.supermarket,
        details={
            'target_membership_id': str(target_membership.pk),
            'target_email': target_membership.user.email,
            'role_code': role.code,
        }
    )
    return True

def get_membership_permission_codes(membership):
    return set(
        AccessPermission.objects.filter(
            is_active=True,
            scope=AccessPermission.Scope.SUPERMARKET,
            role_assignments__role__supermarket_members__membership=membership,
            role_assignments__role__supermarket_members__is_active=True,
            role_assignments__role__is_active=True,
            role_assignments__role__supermarket_id=membership.supermarket_id,
        ).values_list('code', flat=True).distinct()
    )

@transaction.atomic
def create_supermarket_role(actor_membership, name, code, description='', permission_codes=None):
    if not membership_has_permission(
        actor_membership,
        'roles.manage'
    ):
        raise PermissionDenied(
            "You cannot create supermarket roles."
        )
    if actor_membership.status != TenantMembership.Status.ACTIVE:
        raise PermissionDenied("Your membership is inactive.")
    if not actor_membership.user.is_active:
        raise PermissionDenied("Your account is inactive.")
    supermarket = actor_membership.supermarket
    if supermarket.status != Supermarket.Status.ACTIVE:
        raise PermissionDenied("Supermarket is not active.")
    if not code or not name:
        raise ValidationError("Role name and code are required.")
    permission_codes = set(permission_codes or [])
    permissions = list(
        AccessPermission.objects.filter(
            code__in=permission_codes,
            scope=AccessPermission.Scope.SUPERMARKET,
            is_active=True
        )
    )
    if len(permissions) != len(permission_codes):
        raise ValidationError(
            "One or more permissions are invalid or inactive."
        )
    actor_permissions = get_membership_permission_codes(
        actor_membership
    )
    if not permission_codes.issubset(actor_permissions):
        raise PermissionDenied(
            "You cannot grant permissions you do not possess."
        )
    role = Role(
        supermarket=supermarket,
        name=name,
        code=code,
        description=description,
        scope=Role.Scope.SUPERMARKET,
        is_system_role=False
    )
    role.full_clean()
    role.save()
    for permission in permissions:

        assignment = RolePermission(
            role=role,
            permission=permission
        )
        assignment.full_clean()
        assignment.save()
    record_audit_event(
        actor=actor_membership.user,
        action='supermarket.role.created',
        scope='supermarket',
        target=role,
        supermarket=supermarket,
        details={
            'role_name': role.name,
            'role_code': role.code,
            'permissions': sorted(permission_codes),
        }
    )
    return role

@transaction.atomic
def set_supermarket_role_permissions(actor_membership, role, permission_codes):
    if (
        actor_membership.status != TenantMembership.Status.ACTIVE
        or not actor_membership.user.is_active
        or actor_membership.supermarket.status != Supermarket.Status.ACTIVE
    ):
        raise PermissionDenied("Your supermarket access is inactive.")
    if not membership_has_permission(
        actor_membership,
        'roles.manage'
    ):
        raise PermissionDenied(
            "You cannot manage role permissions."
        )
    if (
        actor_membership.supermarket_id
        != role.supermarket_id
        or role.scope != Role.Scope.SUPERMARKET
    ):
        raise PermissionDenied(
            "You cannot modify roles belonging to another supermarket."
        )
    if not role.is_active:
        raise ValidationError("Inactive roles cannot be modified.")
    if role.is_system_role:
        raise PermissionDenied(
            "System roles cannot be modified through this operation."
        )
    permission_codes = set(permission_codes)
    permissions = list(
        AccessPermission.objects.filter(
            code__in=permission_codes,
            scope=AccessPermission.Scope.SUPERMARKET,
            is_active=True
        )
    )
    if len(permissions) != len(permission_codes):
        raise ValidationError(
            "One or more permissions are invalid or inactive."
        )
    actor_permissions = get_membership_permission_codes(
        actor_membership
    )
    if not permission_codes.issubset(actor_permissions):
        raise PermissionDenied(
            "You cannot grant permissions you do not possess."
        )
    previous_permissions = set(role.permissions.values_list('code', flat=True))
    for assignment in RolePermission.objects.filter(role=role):
        if assignment.permission.code not in permission_codes:
            assignment.delete()
    for permission in permissions:
        RolePermission.objects.get_or_create(
            role=role,
            permission=permission
        )
    record_audit_event(
        actor=actor_membership.user,
        action='supermarket.role.permissions_updated',
        scope='supermarket',
        target=role,
        supermarket=actor_membership.supermarket,
        details={
            'role_code': role.code,
            'previous_permissions': sorted(previous_permissions),
            'new_permissions': sorted(permission_codes),
    }
    )
    return role