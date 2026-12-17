from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from supermarkets.models import BaseModel, Supermarket
from catalog.models import BranchListing
from marketplace.models import Order


class CustomerProfile(BaseModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_profile")
    date_of_birth = models.DateField(null=True, blank=True)
    marketing_opt_in = models.BooleanField(default=False)
    preferred_language = models.CharField(max_length=10, default="en")

    def __str__(self):
        return f"Customer: {self.user.email}"


class CustomerAddress(BaseModel):
    class AddressType(models.TextChoices):
        DELIVERY = "delivery", "Delivery"
        BILLING = "billing", "Billing"
        BOTH = "both", "Both"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_addresses")
    label = models.CharField(max_length=80, blank=True)
    recipient_name = models.CharField(max_length=160)
    phone_number = models.CharField(max_length=25)
    address_type = models.CharField(max_length=12, choices=AddressType.choices, default=AddressType.DELIVERY)
    country = models.CharField(max_length=100, default="Rwanda")
    province = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    cell = models.CharField(max_length=100, blank=True)
    village = models.CharField(max_length=100, blank=True)
    street_address = models.CharField(max_length=255, blank=True)
    delivery_instructions = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        indexes = [models.Index(fields=["user", "is_default"])]


class TenantCustomer(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="customers")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="supermarket_customer_records")
    customer_code = models.CharField(max_length=60)
    customer_name = models.CharField(max_length=180)
    phone = models.CharField(max_length=25, blank=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "customer_code"], name="unique_customer_code_per_supermarket")]
        ordering = ["customer_name"]


class CustomerGroup(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.CASCADE, related_name="customer_groups")
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "name"], name="unique_customer_group_per_supermarket")]


class CustomerGroupMember(BaseModel):
    group = models.ForeignKey(CustomerGroup, on_delete=models.CASCADE, related_name="members")
    customer = models.ForeignKey(TenantCustomer, on_delete=models.CASCADE, related_name="group_memberships")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["group", "customer"], name="unique_customer_group_member")]


class LoyaltyProgram(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="loyalty_programs")
    name = models.CharField(max_length=120)
    points_per_currency_unit = models.DecimalField(max_digits=10, decimal_places=4, default=1)
    minimum_redeem_points = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)


class LoyaltyAccount(BaseModel):
    program = models.ForeignKey(LoyaltyProgram, on_delete=models.PROTECT, related_name="accounts")
    customer = models.ForeignKey(TenantCustomer, on_delete=models.PROTECT, related_name="loyalty_accounts")
    current_points = models.BigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["program", "customer"], name="unique_loyalty_account")]


class LoyaltyTransaction(BaseModel):
    class TransactionType(models.TextChoices):
        EARN = "earn", "Earn"
        REDEEM = "redeem", "Redeem"
        ADJUST = "adjust", "Adjustment"
        EXPIRE = "expire", "Expire"

    account = models.ForeignKey(LoyaltyAccount, on_delete=models.PROTECT, related_name="transactions")
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="loyalty_transactions")
    transaction_type = models.CharField(max_length=10, choices=TransactionType.choices)
    points = models.BigIntegerField()
    description = models.CharField(max_length=255, blank=True)


class Wishlist(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlists")
    name = models.CharField(max_length=100, default="My wishlist")


class WishlistItem(BaseModel):
    wishlist = models.ForeignKey(Wishlist, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="wishlist_items")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["wishlist", "listing"], name="unique_wishlist_listing")]


class ProductReview(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending moderation"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="product_reviews")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="reviews")
    order_item = models.ForeignKey("marketplace.OrderItem", on_delete=models.PROTECT, null=True, blank=True, related_name="reviews")
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)

    def clean(self):
        super().clean()
        if not 1 <= self.rating <= 5:
            raise ValidationError("Rating must be between 1 and 5.")
        if self.order_item_id and self.order_item.listing_id != self.listing_id:
            raise ValidationError("Review listing must match the purchased order item.")
