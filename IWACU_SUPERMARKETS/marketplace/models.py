from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from supermarkets.models import BaseModel, Supermarket, Branch
from catalog.models import BranchListing, ProductVariant


class ShoppingCart(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CONVERTED = "converted", "Converted"
        ABANDONED = "abandoned", "Abandoned"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shopping_carts")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    currency = models.CharField(max_length=3, default="RWF")

    class Meta:
        indexes = [models.Index(fields=["user", "status"])]
        constraints = [models.UniqueConstraint(fields=["user"], condition=Q(status="active"), name="one_active_cart_per_user")]


class CartItem(BaseModel):
    cart = models.ForeignKey(ShoppingCart, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="cart_items")
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=1)

    def clean(self):
        super().clean()
        if self.quantity <= 0:
            raise ValidationError("Cart quantity must be greater than zero.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cart", "listing"], name="unique_listing_per_cart")]


class MarketplaceCheckout(BaseModel):
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        PENDING_PAYMENT = "pending_payment", "Pending payment"
        PAID = "paid", "Paid"
        PARTIAL = "partial", "Partially fulfilled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        FAILED = "failed", "Failed"

    checkout_number = models.CharField(max_length=50, unique=True)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="marketplace_checkouts")
    cart = models.ForeignKey(ShoppingCart, on_delete=models.SET_NULL, null=True, blank=True, related_name="checkouts")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CREATED)
    currency = models.CharField(max_length=3, default="RWF")
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    delivery_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    coupon_code = models.CharField(max_length=80, blank=True)
    idempotency_key = models.CharField(max_length=100, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["customer", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="unique_checkout_idempotency_per_customer",
            )
        ]


class Order(BaseModel):
    class Source(models.TextChoices):
        MARKETPLACE = "marketplace", "Marketplace"
        POS = "pos", "Point of sale"
        MANUAL = "manual", "Manual"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready for collection"
        DISPATCHED = "dispatched", "Dispatched"
        DELIVERED = "delivered", "Delivered"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    checkout = models.ForeignKey(MarketplaceCheckout, on_delete=models.PROTECT, null=True, blank=True, related_name="orders")
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="orders")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="orders")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    order_number = models.CharField(max_length=60, unique=True)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.MARKETPLACE)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    currency = models.CharField(max_length=3, default="RWF")
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    customer_note = models.TextField(blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def clean(self):
        super().clean()
        if self.branch_id and self.supermarket_id and self.branch.supermarket_id != self.supermarket_id:
            raise ValidationError("Order branch must belong to its supermarket.")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["supermarket", "status", "created_at"]), models.Index(fields=["customer", "created_at"])]


class OrderItem(BaseModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="order_items")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT)
    product_name_snapshot = models.CharField(max_length=180)
    variant_name_snapshot = models.CharField(max_length=120, blank=True)
    sku_snapshot = models.CharField(max_length=80, blank=True)
    barcode_snapshot = models.CharField(max_length=80, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=16, decimal_places=2)

    def clean(self):
        super().clean()
        if self.quantity <= 0:
            raise ValidationError("Order quantity must be greater than zero.")
        if self.order_id and self.listing_id and self.order.branch_id != self.listing.branch_id:
            raise ValidationError("Order item listing must belong to the order branch.")
        if min(self.unit_price, self.discount_amount, self.tax_amount, self.line_total) < 0:
            raise ValidationError("Order item amounts cannot be negative.")


class OrderStatusHistory(BaseModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    old_status = models.CharField(max_length=16, blank=True)
    new_status = models.CharField(max_length=16, choices=Order.Status.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]


class OrderAddress(BaseModel):
    class AddressType(models.TextChoices):
        DELIVERY = "delivery", "Delivery"
        BILLING = "billing", "Billing"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="addresses")
    address_type = models.CharField(max_length=10, choices=AddressType.choices)
    recipient_name = models.CharField(max_length=160)
    phone_number = models.CharField(max_length=25)
    country = models.CharField(max_length=100, default="Rwanda")
    province = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    cell = models.CharField(max_length=100, blank=True)
    village = models.CharField(max_length=100, blank=True)
    street_address = models.CharField(max_length=255, blank=True)
    instructions = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["order", "address_type"], name="unique_order_address_type")]


class Coupon(BaseModel):
    class DiscountType(models.TextChoices):
        PERCENT = "percent", "Percentage"
        FIXED = "fixed", "Fixed amount"

    code = models.CharField(max_length=80, unique=True)
    discount_type = models.CharField(max_length=10, choices=DiscountType.choices)
    discount_value = models.DecimalField(max_digits=14, decimal_places=2)
    minimum_order_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    maximum_discount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    per_user_limit = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.discount_value <= 0 or self.minimum_order_amount < 0:
            raise ValidationError("Coupon values are invalid.")
        if self.discount_type == self.DiscountType.PERCENT and self.discount_value > 100:
            raise ValidationError("Percentage discount cannot exceed 100.")
        if self.expires_at and self.starts_at and self.expires_at <= self.starts_at:
            raise ValidationError("Coupon expiry must follow its start date.")


class CouponRedemption(BaseModel):
    coupon = models.ForeignKey(Coupon, on_delete=models.PROTECT, related_name="redemptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="coupon_redemptions")
    checkout = models.ForeignKey(MarketplaceCheckout, on_delete=models.PROTECT, related_name="coupon_redemptions")
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["coupon", "checkout"], name="unique_coupon_checkout_redemption")]


class ReturnRequest(BaseModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        RECEIVED = "received", "Received"
        REFUNDED = "refunded", "Refunded"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="return_requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="return_requests")
    reason = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.REQUESTED)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_returns")


class ReturnItem(BaseModel):
    return_request = models.ForeignKey(ReturnRequest, on_delete=models.CASCADE, related_name="items")
    order_item = models.ForeignKey(OrderItem, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    condition = models.CharField(max_length=80, blank=True)

    def clean(self):
        super().clean()
        if self.quantity <= 0:
            raise ValidationError("Return quantity must be positive.")
