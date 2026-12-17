from django.test import TestCase
from django.core.exceptions import PermissionDenied
from accounts.models import User
from supermarkets.models import Supermarket
from access_control.models import Role, PlatformUserRole, AccessPermission, RolePermission
from platform_ops.models import PartnerApplication
from platform_ops.services import approve_partner_application


class PartnerApprovalTests(TestCase):
    def test_super_admin_can_approve_application_and_create_owner(self):
        admin = User.objects.create_user(email="root-platform@example.com", password="TestPassword123!")
        applicant = User.objects.create_user(email="applicant@example.com", password="TestPassword123!")
        role = Role.objects.create(name="Super Admin", code="super-admin", scope=Role.Scope.PLATFORM, is_system_role=True)
        PlatformUserRole.objects.create(user=admin, role=role)
        app = PartnerApplication.objects.create(applicant=applicant, business_name="Approved Market", contact_email="market@example.com", contact_phone="0780000000")
        supermarket = approve_partner_application(application=app, actor=admin)
        self.assertEqual(supermarket.status, Supermarket.Status.ACTIVE)
        membership = applicant.supermarket_memberships.get(supermarket=supermarket)
        self.assertTrue(membership.assigned_roles.filter(role__code="owner", is_active=True).exists())
        self.assertTrue(hasattr(supermarket, "accounting_entity"))

    def test_unprivileged_user_cannot_approve_application(self):
        actor = User.objects.create_user(email="regular@example.com", password="TestPassword123!")
        applicant = User.objects.create_user(email="applicant2@example.com", password="TestPassword123!")
        app = PartnerApplication.objects.create(applicant=applicant, business_name="Denied Market", contact_email="denied@example.com", contact_phone="0780000001")
        with self.assertRaises(PermissionDenied):
            approve_partner_application(application=app, actor=actor)
