from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from supermarkets.models import BaseModel, Branch, Supermarket
from catalog.models import BranchListing


class InventoryLocation(BaseModel):
    class LocationType(models.TextChoices):
        STORE = "store", "Store floor"
        STOCKROOM = "stockroom", "Stockroom"
        WAREHOUSE = "warehouse", "Warehouse"
        DAMAGED = "damaged", "Damaged goods"
        OTHER = "other", "Other"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="inventory_locations")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=40)
    location_type = models.CharField(max_length=16, choices=LocationType.choices, default=LocationType.STOCKROOM)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.branch.branch_name} - {self.name}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["branch", "code"], name="unique_inventory_location_code"),
            models.UniqueConstraint(fields=["branch"], condition=Q(is_default=True), name="one_default_inventory_location_per_branch"),
        ]


class StockBalance(BaseModel):
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="stock_balances")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="stock_balances")
    quantity_on_hand = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    reserved_quantity = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    reorder_level = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    @property
    def available_quantity(self):
        return self.quantity_on_hand - self.reserved_quantity

    def clean(self):
        super().clean()
        if self.listing_id and self.location_id and self.listing.branch_id != self.location.branch_id:
            raise ValidationError("Stock location must belong to the listing's branch.")
        if min(self.quantity_on_hand, self.reserved_quantity, self.reorder_level) < 0:
            raise ValidationError("Stock quantities cannot be negative.")
        if self.reserved_quantity > self.quantity_on_hand:
            raise ValidationError("Reserved stock cannot exceed stock on hand.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "location"], name="unique_stock_balance_listing_location"),
            models.CheckConstraint(condition=Q(quantity_on_hand__gte=0), name="stock_on_hand_nonnegative"),
            models.CheckConstraint(condition=Q(reserved_quantity__gte=0), name="stock_reserved_nonnegative"),
        ]
        indexes = [models.Index(fields=["location", "listing"])]


class StockMovement(BaseModel):
    class MovementType(models.TextChoices):
        RECEIPT = "receipt", "Goods receipt"
        SALE = "sale", "Sale"
        RETURN = "return", "Return"
        ADJUSTMENT_IN = "adjustment_in", "Adjustment in"
        ADJUSTMENT_OUT = "adjustment_out", "Adjustment out"
        TRANSFER_IN = "transfer_in", "Transfer in"
        TRANSFER_OUT = "transfer_out", "Transfer out"
        DAMAGE = "damage", "Damage"
        RESERVATION_RELEASE = "reservation_release", "Reservation release"

    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="stock_movements")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="stock_movements")
    movement_type = models.CharField(max_length=24, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    quantity_delta = models.DecimalField(max_digits=18, decimal_places=3, help_text="Positive adds stock; negative removes stock.")
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    reference_type = models.CharField(max_length=80, blank=True)
    reference_id = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    def clean(self):
        super().clean()
        if self.quantity <= 0 or self.quantity_delta == 0:
            raise ValidationError("Movement quantity and delta must be non-zero and quantity must be positive.")
        if self.listing_id and self.location_id and self.listing.branch_id != self.location.branch_id:
            raise ValidationError("Movement location must match the listing branch.")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["listing", "created_at"]), models.Index(fields=["reference_type", "reference_id"])]


class StockReservation(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMMITTED = "committed", "Committed"
        RELEASED = "released", "Released"
        EXPIRED = "expired", "Expired"

    order_item = models.ForeignKey("marketplace.OrderItem", on_delete=models.PROTECT, related_name="stock_reservations")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="reservations")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="reservations")
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    expires_at = models.DateTimeField(null=True, blank=True)

    def clean(self):
        super().clean()
        if self.quantity <= 0:
            raise ValidationError("Reservation quantity must be positive.")
        if self.listing_id and self.location_id and self.listing.branch_id != self.location.branch_id:
            raise ValidationError("Reservation location must match listing branch.")

    class Meta:
        indexes = [models.Index(fields=["status", "expires_at"])]


class StockTransfer(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        IN_TRANSIT = "in_transit", "In transit"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="stock_transfers")
    source_location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="outgoing_transfers")
    destination_location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="incoming_transfers")
    transfer_number = models.CharField(max_length=50, unique=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="requested_stock_transfers")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_stock_transfers")
    notes = models.TextField(blank=True)

    def clean(self):
        super().clean()
        if self.source_location_id and self.destination_location_id:
            if self.source_location_id == self.destination_location_id:
                raise ValidationError("Source and destination locations must differ.")
            if self.source_location.branch.supermarket_id != self.supermarket_id or self.destination_location.branch.supermarket_id != self.supermarket_id:
                raise ValidationError("Both locations must belong to this supermarket.")


class StockTransferItem(BaseModel):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="transfer_items")
    quantity_requested = models.DecimalField(max_digits=18, decimal_places=3)
    quantity_sent = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    quantity_received = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    def clean(self):
        super().clean()
        if self.quantity_requested <= 0 or self.quantity_sent < 0 or self.quantity_received < 0:
            raise ValidationError("Transfer quantities are invalid.")
        if self.quantity_received > self.quantity_sent or self.quantity_sent > self.quantity_requested:
            raise ValidationError("Transfer quantities exceed requested or sent quantities.")
        if self.transfer_id and self.listing_id and self.listing.tenant_product.supermarket_id != self.transfer.supermarket_id:
            raise ValidationError("Listing must belong to the transfer supermarket.")


class StockAdjustment(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="stock_adjustments")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="adjustments")
    adjustment_number = models.CharField(max_length=50, unique=True)
    reason = models.CharField(max_length=160)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="stock_adjustments_created")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_adjustments_approved")

    def clean(self):
        super().clean()
        if self.location_id and self.location.branch.supermarket_id != self.supermarket_id:
            raise ValidationError("Adjustment location must belong to its supermarket.")


class StockAdjustmentItem(BaseModel):
    adjustment = models.ForeignKey(StockAdjustment, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT)
    quantity_delta = models.DecimalField(max_digits=18, decimal_places=3)
    notes = models.CharField(max_length=255, blank=True)

    def clean(self):
        super().clean()
        if self.quantity_delta == 0:
            raise ValidationError("Adjustment quantity cannot be zero.")
        if self.adjustment_id and self.listing_id and self.listing.branch_id != self.adjustment.location.branch_id:
            raise ValidationError("Adjustment listing must belong to the adjustment branch.")


class StockCount(BaseModel):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        CANCELLED = "cancelled", "Cancelled"

    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="stock_counts")
    count_number = models.CharField(max_length=50, unique=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    counted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="stock_counts")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_stock_counts")
    counted_at = models.DateTimeField(null=True, blank=True)


class StockCountItem(BaseModel):
    stock_count = models.ForeignKey(StockCount, on_delete=models.CASCADE, related_name="items")
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT)
    system_quantity = models.DecimalField(max_digits=18, decimal_places=3)
    counted_quantity = models.DecimalField(max_digits=18, decimal_places=3)
    notes = models.CharField(max_length=255, blank=True)

    @property
    def variance(self):
        return self.counted_quantity - self.system_quantity


class ProductBatch(BaseModel):
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="batches")
    batch_number = models.CharField(max_length=80)
    manufacture_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["listing", "batch_number"], name="unique_batch_per_listing")]


class BatchStock(BaseModel):
    batch = models.ForeignKey(ProductBatch, on_delete=models.PROTECT, related_name="balances")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="batch_balances")
    quantity_on_hand = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["batch", "location"], name="unique_batch_location_balance")]
