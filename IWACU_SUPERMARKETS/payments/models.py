from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from supermarkets.models import BaseModel, Supermarket
from marketplace.models import MarketplaceCheckout, Order


class PaymentMethod(BaseModel):
    class MethodType(models.TextChoices):
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        MOBILE_MONEY = "mobile_money", "Mobile money"
        BANK_TRANSFER = "bank_transfer", "Bank transfer"
        ONLINE = "online", "Online gateway"
        OTHER = "other", "Other"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.CASCADE, null=True, blank=True, related_name="payment_methods")
    name = models.CharField(max_length=100)
    method_type = models.CharField(max_length=20, choices=MethodType.choices)
    provider = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "name"], name="unique_payment_method_per_supermarket")]

    def __str__(self):
        return self.name


class Payment(BaseModel):
    class Status(models.TextChoices):
        INITIATED = "initiated", "Initiated"
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        PARTIALLY_REFUNDED = "partially_refunded", "Partially refunded"
        REFUNDED = "refunded", "Refunded"

    checkout = models.ForeignKey(MarketplaceCheckout, on_delete=models.PROTECT, null=True, blank=True, related_name="payments")
    order = models.ForeignKey(Order, on_delete=models.PROTECT, null=True, blank=True, related_name="payments")
    method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.INITIATED)
    provider_reference = models.CharField(max_length=160, blank=True)
    idempotency_key = models.CharField(max_length=120, blank=True, unique=True, null=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    def clean(self):
        super().clean()
        if bool(self.checkout_id) == bool(self.order_id):
            raise ValidationError("A payment must reference exactly one checkout or one order.")
        if self.amount <= 0:
            raise ValidationError("Payment amount must be positive.")
        if self.checkout_id and self.order_id:
            raise ValidationError("Payment cannot reference both checkout and order.")

    class Meta:
        constraints = [models.CheckConstraint(condition=(Q(checkout__isnull=False, order__isnull=True) | Q(checkout__isnull=True, order__isnull=False)), name="payment_exactly_one_target")]
        indexes = [models.Index(fields=["status", "created_at"])]


class PaymentAllocation(BaseModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="allocations")
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payment_allocations")
    allocated_amount = models.DecimalField(max_digits=16, decimal_places=2)

    def clean(self):
        super().clean()
        if self.allocated_amount <= 0:
            raise ValidationError("Allocated amount must be positive.")
        if self.payment_id and self.payment.order_id and self.payment.order_id != self.order_id:
            raise ValidationError("Allocation order must match the payment order.")
        if self.payment_id and self.payment.checkout_id and self.order.checkout_id != self.payment.checkout_id:
            raise ValidationError("Allocation order must belong to the payment checkout.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["payment", "order"], name="unique_payment_order_allocation")]


class Refund(BaseModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        REJECTED = "rejected", "Rejected"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.REQUESTED)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="refunds_requested")
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="refunds_processed")
    processed_at = models.DateTimeField(null=True, blank=True)


class RefundTransaction(BaseModel):
    refund = models.ForeignKey(Refund, on_delete=models.PROTECT, related_name="transactions")
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refund_transactions")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    provider_reference = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=24, default="pending")


class WebhookEvent(BaseModel):
    provider = models.CharField(max_length=100)
    event_id = models.CharField(max_length=180)
    event_type = models.CharField(max_length=120)
    payload = models.JSONField(default=dict)
    processing_status = models.CharField(max_length=20, default="received")
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider", "event_id"], name="unique_provider_webhook_event")]
