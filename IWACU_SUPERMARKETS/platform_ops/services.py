from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from supermarkets.models import Supermarket, TenantMembership, Branch
from access_control.models import Role, MembershipRole
from access_control.permissions import is_iwacu_super_admin, user_has_platform_permission
from accounting.models import AccountingEntity
from platform_ops.models import PartnerApplication, TenantCommissionRule, CommissionEntry
from audit.services import record_audit_event


def ensure_default_supermarket_roles(supermarket):
    """Create a sensible, supermarket-specific starting role set."""
    from access_control.models import AccessPermission, RolePermission

    all_permissions = list(
        AccessPermission.objects.filter(
            scope=AccessPermission.Scope.SUPERMARKET, is_active=True
        )
    )
    by_code = {permission.code: permission for permission in all_permissions}

    definitions = {
        "owner": ("Owner", set(by_code)),
        "manager": (
            "Manager",
            {
                "branches.view", "branches.manage",
                "memberships.view", "memberships.manage",
                "employees.view", "employees.create", "employees.update",
                "employees.terminate", "roles.view", "roles.manage",
                "catalog.view", "catalog.manage", "listings.manage",
                "pricing.manage", "inventory.view", "inventory.adjust",
                "inventory.transfer", "inventory.count",
                "procurement.view", "procurement.manage", "procurement.receive",
                "sales.view", "sales.create", "sales.cancel",
                "orders.view", "orders.manage", "payments.view",
                "payments.record", "delivery.view", "delivery.manage",
                "customers.view", "customers.manage", "loyalty.manage",
                "hr.view", "hr.manage", "support.create", "support.view",
            },
        ),
        "cashier": (
            "Cashier",
            {"catalog.view", "sales.view", "sales.create", "customers.view", "orders.view"},
        ),
        "stock-manager": (
            "Stock Manager",
            {"catalog.view", "inventory.view", "inventory.adjust", "inventory.transfer", "inventory.count", "procurement.view", "procurement.receive"},
        ),
        "accountant": (
            "Accountant",
            {"sales.view", "payments.view", "procurement.view", "finance.view", "finance.expenses.manage", "finance.journals.manage", "finance.reports.view", "payroll.view"},
        ),
    }

    for code, (name, permission_codes) in definitions.items():
        role, _ = Role.objects.get_or_create(
            supermarket=supermarket, code=code, scope=Role.Scope.SUPERMARKET,
            defaults={
                "name": name,
                "description": f"Default {name} role",
                "is_system_role": True,
            },
        )
        role.name = name
        role.description = f"Default {name} role"
        role.is_system_role = True
        role.is_active = True
        role.save()

        for permission_code in permission_codes:
            permission = by_code.get(permission_code)
            if permission:
                RolePermission.objects.get_or_create(role=role, permission=permission)

    return Role.objects.filter(
        supermarket=supermarket, scope=Role.Scope.SUPERMARKET
    )


@transaction.atomic
def approve_partner_application(*, application, actor, first_branch_name="Main Branch", branch_code="MAIN"):
    if not (is_iwacu_super_admin(actor) or user_has_platform_permission(actor, "platform.partners.approve")):
        raise PermissionDenied("You are not allowed to approve partner applications.")
    application = PartnerApplication.objects.select_for_update().get(pk=application.pk)
    if application.status not in {PartnerApplication.Status.SUBMITTED, PartnerApplication.Status.UNDER_REVIEW}:
        raise ValidationError("Only submitted or under-review applications can be approved.")
    slug = slugify(application.business_name) or f"supermarket-{uuid4().hex[:8]}"
    base_slug = slug
    suffix = 1
    while Supermarket.objects.filter(slug=slug).exists():
        suffix += 1
        slug = f"{base_slug}-{suffix}"
    registration_number = application.registration_number.strip() or None
    if registration_number and Supermarket.objects.filter(registration_number=registration_number).exists():
        raise ValidationError("A supermarket with this registration number already exists.")
    supermarket = Supermarket.objects.create(
        business_name=application.business_name,
        legal_name=application.legal_name,
        slug=slug,
        registration_number=registration_number,
        contact_email=application.contact_email,
        contact_phone=application.contact_phone,
        status=Supermarket.Status.ACTIVE,
    )
    branch = Branch.objects.create(
        supermarket=supermarket, branch_name=first_branch_name,
        branch_code=branch_code, is_headquarters=True,
    )
    membership = TenantMembership.objects.create(
        user=application.applicant, supermarket=supermarket,
        status=TenantMembership.Status.ACTIVE,
        invited_by=actor, joined_at=timezone.now(),
    )
    roles = ensure_default_supermarket_roles(supermarket)
    owner_role = roles.get(code="owner")
    MembershipRole.objects.create(membership=membership, role=owner_role, assigned_by=actor, is_active=True)
    AccountingEntity.objects.create(
        supermarket=supermarket,
        entity_type=AccountingEntity.EntityType.SUPERMARKET,
        entity_code=f"SM-{supermarket.pk.hex[:12].upper()}",
        name=supermarket.business_name,
        currency=supermarket.default_currency,
    )
    application.status = PartnerApplication.Status.APPROVED
    application.reviewed_by = actor
    application.reviewed_at = timezone.now()
    application.resulting_supermarket = supermarket
    application.save(update_fields=["status", "reviewed_by", "reviewed_at", "resulting_supermarket", "updated_at"])
    record_audit_event(actor=actor, action="platform.partner.approved", scope="platform", target=supermarket, details={"application_id": str(application.pk), "owner_email": application.applicant.email, "branch_id": str(branch.pk)})
    return supermarket


@transaction.atomic
def calculate_order_commission(order):
    if order.source != "marketplace":
        raise ValidationError("IWACU commissions apply to marketplace orders only.")
    existing = CommissionEntry.objects.filter(order=order).first()
    if existing:
        return existing
    today = timezone.localdate()
    rule = TenantCommissionRule.objects.filter(
        supermarket=order.supermarket, is_active=True,
        effective_from__lte=today,
    ).filter(models_q_effective_to()).select_related("plan").order_by("-effective_from").first()
    if not rule:
        raise ValidationError("No active commission rule exists for this supermarket.")
    rate = rule.commission_rate if rule.commission_rate is not None else rule.plan.commission_rate
    gross = Decimal(order.subtotal)
    amount = (gross * rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return CommissionEntry.objects.create(
        order=order, supermarket=order.supermarket, gross_amount=gross,
        commission_rate=rate, commission_amount=amount,
        status=CommissionEntry.Status.CONFIRMED,
    )


def models_q_effective_to():
    from django.db.models import Q
    return Q(effective_to__isnull=True) | Q(effective_to__gte=timezone.localdate())
