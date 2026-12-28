from django.core.management.base import BaseCommand
from django.db import transaction
from access_control.models import Role, AccessPermission, RolePermission

PERMISSIONS = [
    # Platform
    ("platform.users.view", "View platform users", "Users", "platform"),
    ("platform.users.suspend", "Suspend platform users", "Users", "platform"),
    ("platform.admins.view", "View platform administrators", "Admins", "platform"),
    ("platform.admins.assign_roles", "Assign platform administrator roles", "Admins", "platform"),
    ("platform.partners.view", "View partner applications and supermarkets", "Partnerships", "platform"),
    ("platform.partners.approve", "Approve partner applications", "Partnerships", "platform"),
    ("platform.partners.suspend", "Suspend partner supermarkets", "Partnerships", "platform"),
    ("platform.finance.view", "View IWACU financial records", "Finance", "platform"),
    ("platform.commissions.manage", "Manage platform commissions", "Finance", "platform"),
    ("platform.subscriptions.manage", "Manage partner subscriptions", "Subscriptions", "platform"),
    ("platform.payouts.manage", "Approve and manage seller payouts", "Finance", "platform"),
    ("platform.settings.manage", "Manage platform settings", "Settings", "platform"),
    ("platform.catalog.manage", "Manage global product catalogue reference data", "Catalogue", "platform"),
    ("platform.audit.view", "View platform audit history", "Security", "platform"),
    ("platform.support.manage", "Manage platform support tickets", "Support", "platform"),
    # Supermarket
    ("branches.view", "View branches", "Branches", "supermarket"),
    ("branches.manage", "Create and manage branches", "Branches", "supermarket"),
    ("memberships.view", "View supermarket memberships", "Memberships", "supermarket"),
    ("memberships.manage", "Invite and manage supermarket memberships", "Memberships", "supermarket"),
    ("employees.view", "View employees", "Employees", "supermarket"),
    ("employees.create", "Create employee records", "Employees", "supermarket"),
    ("employees.update", "Update employee records", "Employees", "supermarket"),
    ("employees.terminate", "Terminate employees", "Employees", "supermarket"),
    ("roles.view", "View supermarket roles", "Access Control", "supermarket"),
    ("roles.manage", "Create and manage supermarket roles", "Access Control", "supermarket"),
    ("catalog.view", "View product catalogue", "Catalogue", "supermarket"),
    ("catalog.manage", "Manage product catalogue", "Catalogue", "supermarket"),
    ("listings.manage", "Manage branch product listings", "Catalogue", "supermarket"),
    ("pricing.manage", "Manage selling prices", "Catalogue", "supermarket"),
    ("inventory.view", "View inventory", "Inventory", "supermarket"),
    ("inventory.adjust", "Adjust stock", "Inventory", "supermarket"),
    ("inventory.transfer", "Transfer stock", "Inventory", "supermarket"),
    ("inventory.count", "Conduct stock counts", "Inventory", "supermarket"),
    ("procurement.view", "View procurement records", "Procurement", "supermarket"),
    ("procurement.manage", "Create and manage purchase orders", "Procurement", "supermarket"),
    ("procurement.receive", "Receive goods", "Procurement", "supermarket"),
    ("sales.view", "View sales", "Sales", "supermarket"),
    ("sales.create", "Create POS sales", "Sales", "supermarket"),
    ("sales.cancel", "Cancel sales", "Sales", "supermarket"),
    ("orders.view", "View customer orders", "Orders", "supermarket"),
    ("orders.manage", "Manage customer orders", "Orders", "supermarket"),
    ("payments.view", "View payment records", "Payments", "supermarket"),
    ("payments.record", "Record payments", "Payments", "supermarket"),
    ("payments.refund", "Process refunds", "Payments", "supermarket"),
    ("delivery.view", "View deliveries", "Delivery", "supermarket"),
    ("delivery.manage", "Manage deliveries", "Delivery", "supermarket"),
    ("customers.view", "View customers", "Customers", "supermarket"),
    ("customers.manage", "Manage customer records", "Customers", "supermarket"),
    ("loyalty.manage", "Manage customer loyalty", "Customers", "supermarket"),
    ("hr.view", "View HR records", "Human Resources", "supermarket"),
    ("hr.manage", "Manage employees and attendance", "Human Resources", "supermarket"),
    ("payroll.view", "View payroll", "Payroll", "supermarket"),
    ("payroll.manage", "Prepare and approve payroll", "Payroll", "supermarket"),
    ("finance.view", "View supermarket financial records", "Finance", "supermarket"),
    ("finance.expenses.manage", "Manage expenses", "Finance", "supermarket"),
    ("finance.journals.manage", "Manage journal entries", "Finance", "supermarket"),
    ("finance.reports.view", "View financial reports", "Finance", "supermarket"),
    ("support.create", "Create support tickets", "Support", "supermarket"),
    ("support.view", "View support tickets", "Support", "supermarket"),
]

PLATFORM_ROLES = {
    "super-admin": {"name": "Super Admin", "description": "Full authority over the IWACU platform.", "permissions": "ALL"},
    "partnership-admin": {"name": "Partnership Admin", "description": "Manages supermarket partnerships.", "permissions": ["platform.partners.view", "platform.partners.approve", "platform.partners.suspend"]},
    "finance-admin": {"name": "Finance Admin", "description": "Manages IWACU financial operations.", "permissions": ["platform.finance.view", "platform.commissions.manage", "platform.subscriptions.manage", "platform.payouts.manage"]},
    "support-admin": {"name": "Support Admin", "description": "Handles platform support.", "permissions": ["platform.users.view", "platform.partners.view", "platform.support.manage"]},
    "technical-admin": {"name": "Technical Admin", "description": "Manages platform settings and audit access.", "permissions": ["platform.settings.manage", "platform.audit.view", "platform.catalog.manage"]},
}


class Command(BaseCommand):
    help = "Create/update IWACU access permissions and platform roles."

    @transaction.atomic
    def handle(self, *args, **options):
        permission_objects = {}
        for code, name, module, scope in PERMISSIONS:
            permission, _ = AccessPermission.objects.update_or_create(
                code=code,
                defaults={"name": name, "module": module, "scope": scope, "is_active": True},
            )
            permission_objects[code] = permission

        platform_permissions = [p for p in permission_objects.values() if p.scope == AccessPermission.Scope.PLATFORM]
        for code, details in PLATFORM_ROLES.items():
            role, _ = Role.objects.get_or_create(
                code=code, scope=Role.Scope.PLATFORM, supermarket=None,
                defaults={"name": details["name"], "description": details["description"], "is_system_role": True},
            )
            role.name = details["name"]
            role.description = details["description"]
            role.is_system_role = True
            role.is_active = True
            role.save()
            chosen = platform_permissions if details["permissions"] == "ALL" else [permission_objects[x] for x in details["permissions"]]
            for permission in chosen:
                RolePermission.objects.get_or_create(role=role, permission=permission)

        self.stdout.write(self.style.SUCCESS(f"Created/updated {len(permission_objects)} permissions and {len(PLATFORM_ROLES)} platform roles."))
