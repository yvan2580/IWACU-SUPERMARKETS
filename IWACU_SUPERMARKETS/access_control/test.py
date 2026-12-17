from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError

from supermarkets.models import Supermarket, TenantMembership

from access_control.models import (
    Role,
    AccessPermission,
    RolePermission,
    PlatformUserRole,
    MembershipRole,
)

from access_control.permissions import (
    is_iwacu_super_admin,
    user_has_platform_permission,
    membership_has_permission,
)

from access_control.services import (
    assign_platform_role,
    create_supermarket_role,
    revoke_platform_role,
    assign_membership_role,
    revoke_membership_role,
    set_supermarket_role_permissions,
)


User = get_user_model()


class PlatformAuthorizationTests(TestCase):

    def setUp(self):

        self.super_admin = User.objects.create_user(
            email='superadmin@example.com',
            password='TestPassword123!'
        )

        self.other_admin = User.objects.create_user(
            email='otheradmin@example.com',
            password='TestPassword123!'
        )

        self.target_user = User.objects.create_user(
            email='finance@example.com',
            password='TestPassword123!'
        )

        self.super_admin_role = Role.objects.create(
            name='Super Admin',
            code='super-admin',
            scope=Role.Scope.PLATFORM,
            is_system_role=True
        )

        PlatformUserRole.objects.create(
            user=self.super_admin,
            role=self.super_admin_role
        )

        self.finance_role = Role.objects.create(
            name='Finance Admin',
            code='finance-admin',
            scope=Role.Scope.PLATFORM
        )

        self.finance_permission = AccessPermission.objects.create(
            code='platform.finance.view',
            name='View Platform Finance',
            module='Finance',
            scope=AccessPermission.Scope.PLATFORM
        )

        RolePermission.objects.create(
            role=self.finance_role,
            permission=self.finance_permission
        )

    def test_super_admin_has_full_platform_authority(self):

        self.assertTrue(
            is_iwacu_super_admin(self.super_admin)
        )

        self.assertTrue(
            user_has_platform_permission(
                self.super_admin,
                'platform.finance.view'
            )
        )

    def test_other_admin_needs_assigned_permission(self):

        PlatformUserRole.objects.create(
            user=self.other_admin,
            role=self.finance_role
        )

        self.assertTrue(
            user_has_platform_permission(
                self.other_admin,
                'platform.finance.view'
            )
        )

        self.assertFalse(
            user_has_platform_permission(
                self.other_admin,
                'platform.partners.approve'
            )
        )

    def test_super_admin_can_assign_platform_role(self):

        assignment = assign_platform_role(
            actor=self.super_admin,
            target_user=self.target_user,
            role=self.finance_role
        )

        self.assertTrue(assignment.is_active)

        self.assertTrue(
            user_has_platform_permission(
                self.target_user,
                'platform.finance.view'
            )
        )

    def test_super_admin_can_revoke_platform_role(self):

        assign_platform_role(
            actor=self.super_admin,
            target_user=self.target_user,
            role=self.finance_role
        )

        result = revoke_platform_role(
            actor=self.super_admin,
            target_user=self.target_user,
            role=self.finance_role
        )

        self.assertTrue(result)

        self.assertFalse(
            user_has_platform_permission(
                self.target_user,
                'platform.finance.view'
            )
        )

    def test_other_admin_cannot_assign_platform_roles(self):

        with self.assertRaises(PermissionDenied):

            assign_platform_role(
                actor=self.other_admin,
                target_user=self.target_user,
                role=self.finance_role
            )


class SupermarketAuthorizationTests(TestCase):

    def setUp(self):

        self.manager_user = User.objects.create_user(
            email='manager@example.com',
            password='TestPassword123!'
        )

        self.employee_user = User.objects.create_user(
            email='cashier@example.com',
            password='TestPassword123!'
        )

        self.other_user = User.objects.create_user(
            email='other@example.com',
            password='TestPassword123!'
        )

        self.supermarket = Supermarket.objects.create(
            business_name='Supermarket A',
            slug='supermarket-a',
            status=Supermarket.Status.ACTIVE
        )

        self.other_supermarket = Supermarket.objects.create(
            business_name='Supermarket B',
            slug='supermarket-b',
            status=Supermarket.Status.ACTIVE
        )

        self.manager_membership = TenantMembership.objects.create(
            user=self.manager_user,
            supermarket=self.supermarket,
            status=TenantMembership.Status.ACTIVE
        )

        self.employee_membership = TenantMembership.objects.create(
            user=self.employee_user,
            supermarket=self.supermarket,
            status=TenantMembership.Status.ACTIVE
        )

        self.other_membership = TenantMembership.objects.create(
            user=self.other_user,
            supermarket=self.other_supermarket,
            status=TenantMembership.Status.ACTIVE
        )

        self.role_manage_permission = AccessPermission.objects.create(
            code='roles.manage',
            name='Manage Roles',
            module='Access Control',
            scope=AccessPermission.Scope.SUPERMARKET
        )

        self.sales_permission = AccessPermission.objects.create(
            code='sales.view',
            name='View Sales',
            module='Sales',
            scope=AccessPermission.Scope.SUPERMARKET
        )

        self.manager_role = Role.objects.create(
            supermarket=self.supermarket,
            name='Manager',
            code='manager',
            scope=Role.Scope.SUPERMARKET
        )

        self.cashier_role = Role.objects.create(
            supermarket=self.supermarket,
            name='Cashier',
            code='cashier',
            scope=Role.Scope.SUPERMARKET
        )

        RolePermission.objects.create(
            role=self.manager_role,
            permission=self.role_manage_permission
        )

        RolePermission.objects.create(
            role=self.manager_role,
            permission=self.sales_permission
        )

        RolePermission.objects.create(
            role=self.cashier_role,
            permission=self.sales_permission
        )

        MembershipRole.objects.create(
            membership=self.manager_membership,
            role=self.manager_role,
            is_active=True
        )

    def test_manager_has_assigned_permission(self):

        self.assertTrue(
            membership_has_permission(
                self.manager_membership,
                'roles.manage'
            )
        )

    def test_manager_can_assign_cashier_role(self):

        assignment = assign_membership_role(
            actor_membership=self.manager_membership,
            target_membership=self.employee_membership,
            role=self.cashier_role
        )

        self.assertTrue(assignment.is_active)

        self.assertTrue(
            membership_has_permission(
                self.employee_membership,
                'sales.view'
            )
        )

    def test_manager_can_revoke_cashier_role(self):

        assign_membership_role(
            actor_membership=self.manager_membership,
            target_membership=self.employee_membership,
            role=self.cashier_role
        )

        result = revoke_membership_role(
            actor_membership=self.manager_membership,
            target_membership=self.employee_membership,
            role=self.cashier_role
        )

        self.assertTrue(result)

        self.assertFalse(
            membership_has_permission(
                self.employee_membership,
                'sales.view'
            )
        )

    def test_manager_cannot_manage_another_supermarket(self):

        with self.assertRaises(PermissionDenied):

            assign_membership_role(
                actor_membership=self.manager_membership,
                target_membership=self.other_membership,
                role=self.cashier_role
            )

    def test_manager_cannot_grant_unavailable_permissions(self):

        sensitive_permission = AccessPermission.objects.create(
            code='employees.delete',
            name='Delete Employees',
            module='Employees',
            scope=AccessPermission.Scope.SUPERMARKET
        )

        restricted_role = Role.objects.create(
            supermarket=self.supermarket,
            name='Restricted Administrator',
            code='restricted-admin',
            scope=Role.Scope.SUPERMARKET
        )

        RolePermission.objects.create(
            role=restricted_role,
            permission=sensitive_permission
        )

        with self.assertRaises(PermissionDenied):

            assign_membership_role(
                actor_membership=self.manager_membership,
                target_membership=self.employee_membership,
                role=restricted_role
            )

    def test_last_owner_cannot_be_removed(self):

        owner_role = Role.objects.create(
            supermarket=self.supermarket,
            name='Owner',
            code='owner',
            scope=Role.Scope.SUPERMARKET
        )

        MembershipRole.objects.create(
            membership=self.employee_membership,
            role=owner_role,
            is_active=True
        )

        with self.assertRaises(ValidationError):

            revoke_membership_role(
                actor_membership=self.manager_membership,
                target_membership=self.employee_membership,
                role=owner_role
            )

    from access_control.services import (create_supermarket_role, set_supermarket_role_permissions,)
    def test_manager_can_create_role(self):
        role = create_supermarket_role(
            actor_membership=self.manager_membership,
            name='Sales Supervisor',
            code='sales-supervisor',
            permission_codes=['sales.view']
        )
        self.assertEqual(role.supermarket, self.supermarket)
        self.assertTrue(
        role.permissions.filter(code='sales.view').exists()
    )
    def test_manager_cannot_create_role_with_unavailable_permission(self):
        AccessPermission.objects.create(
            code='employees.delete',
            name='Delete Employees',
            module='Employees',
            scope=AccessPermission.Scope.SUPERMARKET
        )

        with self.assertRaises(PermissionDenied):

            create_supermarket_role(
                actor_membership=self.manager_membership,
                name='Finance Administrator',
                code='finance-administrator',
                permission_codes=['employees.delete']
            )
    def test_manager_cannot_modify_another_supermarkets_role(self):
        other_role = Role.objects.create(
            supermarket=self.other_supermarket,
            name='Other Cashier',
            code='cashier',
            scope=Role.Scope.SUPERMARKET
        )
        with self.assertRaises(PermissionDenied):
            set_supermarket_role_permissions(
                actor_membership=self.manager_membership,
                role=other_role,
                permission_codes=[]
            )