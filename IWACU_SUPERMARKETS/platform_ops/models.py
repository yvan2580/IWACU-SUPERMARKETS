from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from supermarkets.models import BaseModel, Supermarket
from marketplace.models import Order


class PartnerApplication(BaseModel):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="partner_applications")
    business_name = models.CharField(max_length=180)
    legal_name = models.CharField(max_length=200, blank=True)
    registration_number = models.CharField(max_length=80, blank=True)
    contact_email = models.EmailField()
    contact_phone = models.CharField(max_length=25)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="partner_applications_reviewed")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    resulting_supermarket = models.OneToOneField(Supermarket, on_delete=models.PROTECT, null=True, blank=True, related_name="partner_application")


class PartnerAgreement(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="agreements")
    agreement_number = models.CharField(max_length=60, unique=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    document_url = models.URLField(blank=True)
    status = models.CharField(max_length=16, default="active")
    signed_by_name = models.CharField(max_length=160, blank=True)


class SubscriptionPlan(BaseModel):
    class BillingCycle(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        YEARLY = "yearly", "Yearly"

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    billing_cycle = models.CharField(max_length=12, choices=BillingCycle.choices, default=BillingCycle.MONTHLY)
    is_active = models.BooleanField(default=True)


class TenantSubscription(BaseModel):
    class Status(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        PAST_DUE = "past_due", "Past due"
        SUSPENDED = "suspended", "Suspended"
        CANCELLED = "cancelled", "Cancelled"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="subscriptions")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name="subscriptions")
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    next_billing_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.TRIAL)


class SubscriptionInvoice(BaseModel):
    subscription = models.ForeignKey(TenantSubscription, on_delete=models.PROTECT, related_name="invoices")
    invoice_number = models.CharField(max_length=60, unique=True)
    issue_date = models.DateField()
    due_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    status = models.CharField(max_length=16, default="unpaid")
    paid_at = models.DateTimeField(null=True, blank=True)


class CommissionPlan(BaseModel):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    commission_rate = models.DecimalField(max_digits=7, decimal_places=4)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.commission_rate < 0 or self.commission_rate > 100:
            raise ValidationError("Commission rate must be between 0 and 100.")


class TenantCommissionRule(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="commission_rules")
    plan = models.ForeignKey(CommissionPlan, on_delete=models.PROTECT, related_name="tenant_rules")
    commission_rate = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        rate = self.commission_rate if self.commission_rate is not None else self.plan.commission_rate
        if rate < 0 or rate > 100:
            raise ValidationError("Commission rate must be between 0 and 100.")
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError("Commission end date cannot precede its start date.")


class CommissionEntry(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        REVERSED = "reversed", "Reversed"
        SETTLED = "settled", "Settled"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="commission_entries")
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="commission_entries")
    gross_amount = models.DecimalField(max_digits=16, decimal_places=2)
    commission_rate = models.DecimalField(max_digits=7, decimal_places=4)
    commission_amount = models.DecimalField(max_digits=16, decimal_places=2)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["order"], name="unique_commission_per_order")]


class PayoutAccount(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="payout_accounts")
    account_type = models.CharField(max_length=30)
    account_name = models.CharField(max_length=160)
    account_reference = models.CharField(max_length=160)
    provider = models.CharField(max_length=100, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)


class SellerSettlement(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="settlements")
    settlement_number = models.CharField(max_length=60, unique=True)
    period_start = models.DateField()
    period_end = models.DateField()
    total_sales = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_commission = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_refunds = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)


class SellerSettlementLine(BaseModel):
    settlement = models.ForeignKey(SellerSettlement, on_delete=models.CASCADE, related_name="lines")
    commission_entry = models.ForeignKey(CommissionEntry, on_delete=models.PROTECT, related_name="settlement_lines")
    gross_amount = models.DecimalField(max_digits=16, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=16, decimal_places=2)
    net_amount = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["settlement", "commission_entry"], name="unique_settlement_commission_line")]


class Payout(BaseModel):
    settlement = models.ForeignKey(SellerSettlement, on_delete=models.PROTECT, related_name="payouts")
    payout_account = models.ForeignKey(PayoutAccount, on_delete=models.PROTECT, related_name="payouts")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    reference = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=16, default="pending")
    paid_at = models.DateTimeField(null=True, blank=True)
