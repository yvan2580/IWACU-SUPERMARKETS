from django.core.management.base import BaseCommand
from django.db import transaction

from access_control.models import (
    Role,
    AccessPermission,
    RolePermission,
)


PERMISSIONS = [
    # IWACU platform permissions
    ('platform.users.view', 'View Users', 'Users', 'platform'),
    ('platform.users.suspend', 'Suspend Users', 'Users', 'platform'),

    ('platform.admins.view', 'View Administrators', 'Admins', 'platform'),
    ('platform.admins.assign_roles', 'Manage Administrator Roles', 'Admins', 'platform'),

    ('platform.partners.view', 'View Partners', 'Partnerships', 'platform'),
    ('platform.partners.approve', 'Approve Partners', 'Partnerships', 'platform'),
    ('platform.partners.suspend', 'Suspend Partners', 'Partnerships', 'platform'),

    ('platform.finance.view', 'View Platform Finance', 'Finance', 'platform'),
    ('platform.commissions.manage', 'Manage Commissions', 'Finance', 'platform'),

    ('platform.settings.manage', 'Manage Platform Settings', 'Settings', 'platform'),
    ('platform.audit.view', 'View Audit Logs', 'Security', 'platform'),
    ('platform.support.manage', 'Manage Support', 'Support', 'platform'),

    # Supermarket permissions
    ('branches.view', 'View Branches', 'Branches', 'supermarket'),
    ('branches.manage', 'Manage Branches', 'Branches', 'supermarket'),

    ('memberships.view', 'View Memberships', 'Memberships', 'supermarket'),
    ('memberships.manage', 'Manage Memberships', 'Memberships', 'supermarket'),

    ('employees.view', 'View Employees', 'Employees', 'supermarket'),
    ('employees.create', 'Create Employees', 'Employees', 'supermarket'),
    ('employees.update', 'Update Employees', 'Employees', 'supermarket'),
    ('employees.terminate', 'Terminate Employees', 'Employees', 'supermarket'),

    ('roles.view', 'View Roles', 'Access Control', 'supermarket'),
    ('roles.manage', 'Manage Roles', 'Access Control', 'supermarket'),
]


PLATFORM_ROLES = {
    'super-admin': {
        'name': 'Super Admin',
        'description': 'Full authority over the IWACU platform.',
        'permissions': 'ALL',
    },

    'partnership-admin': {
        'name': 'Partnership Admin',
        'description': 'Manages supermarket partnerships.',
        'permissions': [
            'platform.partners.view',
            'platform.partners.approve',
            'platform.partners.suspend',
        ],
    },

    'finance-admin': {
        'name': 'Finance Admin',
        'description': 'Manages IWACU financial operations.',
        'permissions': [
            'platform.finance.view',
            'platform.commissions.manage',
        ],
    },

    'support-admin': {
        'name': 'Support Admin',
        'description': 'Handles platform support.',
        'permissions': [
            'platform.users.view',
            'platform.partners.view',
            'platform.support.manage',
        ],
    },

    'technical-admin': {
        'name': 'Technical Admin',
        'description': 'Manages platform configuration and security monitoring.',
        'permissions': [
            'platform.settings.manage',
            'platform.audit.view',
        ],
    },
}


class Command(BaseCommand):
    help = 'Creates initial IWACU permissions and platform roles.'
    @transaction.atomic
    def handle(self, *args, **options):
        permission_objects = {}
        for code, name, module, scope in PERMISSIONS:
            permission, _ = AccessPermission.objects.update_or_create(
                code=code,
                defaults={
                    'name': name,
                    'module': module,
                    'scope': scope,
                }
            )
            permission_objects[code] = permission
        platform_permissions = {
            code: permission
            for code, permission in permission_objects.items()
            if permission.scope == AccessPermission.Scope.PLATFORM
        }
        for code, details in PLATFORM_ROLES.items():
            role, _ = Role.objects.get_or_create(
                code=code,
                scope=Role.Scope.PLATFORM,
                supermarket=None,
                defaults={
                    'name': details['name'],
                    'description': details['description'],
                    'is_system_role': True,
                }
            )
            role.name = details['name']
            role.description = details['description']
            role.is_system_role = True
            role.save()
            if details['permissions'] == 'ALL':
                selected_permissions = platform_permissions.values()
            else:
                selected_permissions = [
                    permission_objects[p]
                    for p in details['permissions']
                ]
            for permission in selected_permissions:

                RolePermission.objects.get_or_create(
                    role=role,
                    permission=permission
                )
        self.stdout.write(
            self.style.SUCCESS(
                'IWACU permissions and platform roles created successfully.'
            )
        )