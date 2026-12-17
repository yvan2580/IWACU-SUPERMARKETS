from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from supermarkets.models import BaseModel, Supermarket, Branch
from catalog.models import ProductVariant
from inventory.models import InventoryLocation


class Supplier(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        BLOCKED = "blocked", "Blocked"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="suppliers")
    supplier_name = models.CharField(max_length=180)
    supplier_code = models.CharField(max_length=50)
    contact_person = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=25, blank=True)
    email = models.EmailField(blank=True)
    tax_number = models.CharField(max_length=80, blank=True)
    address = models.TextField(blank=True)
    payment_terms_days = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)

    def __str__(self):
        return self.supplier_name

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "supplier_code"], name="unique_supplier_code_per_supermarket")]
        ordering = ["supplier_name"]


class SupplierProduct(BaseModel):
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="products")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT, related_name="supplier_offers")
    supplier_sku = models.CharField(max_length=80, blank=True)
    last_purchase_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    lead_time_days = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supplier", "variant"], name="unique_supplier_variant")]


class PurchaseOrder(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        PARTIAL = "partial", "Partially received"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="purchase_orders")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="purchase_orders")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    order_number = models.CharField(max_length=50, unique=True)
    order_date = models.DateField()
    expected_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    currency = models.CharField(max_length=3, default="RWF")
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="purchase_orders_requested")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="purchase_orders_approved")
    notes = models.TextField(blank=True)

    def clean(self):
        super().clean()
        if self.branch_id and self.supermarket_id and self.branch.supermarket_id != self.supermarket_id:
            raise ValidationError("Purchase-order branch must belong to its supermarket.")
        if self.supplier_id and self.supermarket_id and self.supplier.supermarket_id != self.supermarket_id:
            raise ValidationError("Supplier must belong to the purchase-order supermarket.")

    class Meta:
        ordering = ["-order_date", "-created_at"]
        indexes = [models.Index(fields=["supermarket", "status"])]


class PurchaseOrderItem(BaseModel):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT)
    quantity_ordered = models.DecimalField(max_digits=18, decimal_places=3)
    quantity_received = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=7, decimal_places=4, default=0)
    line_total = models.DecimalField(max_digits=16, decimal_places=2, default=0)

    def clean(self):
        super().clean()
        if self.quantity_ordered <= 0 or self.quantity_received < 0 or self.quantity_received > self.quantity_ordered:
            raise ValidationError("Purchase quantities are invalid.")
        if self.unit_cost < 0 or self.tax_rate < 0:
            raise ValidationError("Purchase costs and tax rates cannot be negative.")


class GoodsReceipt(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        POSTED = "posted", "Posted"
        CANCELLED = "cancelled", "Cancelled"

    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="goods_receipts")
    destination_location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="goods_receipts")
    receipt_number = models.CharField(max_length=50, unique=True)
    received_at = models.DateTimeField()
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    notes = models.TextField(blank=True)

    def clean(self):
        super().clean()
        if self.destination_location_id and self.purchase_order_id:
            if self.destination_location.branch_id != self.purchase_order.branch_id:
                raise ValidationError("Goods must be received at a location in the purchase-order branch.")


class GoodsReceiptItem(BaseModel):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="items")
    purchase_order_item = models.ForeignKey(PurchaseOrderItem, on_delete=models.PROTECT, related_name="receipt_items")
    quantity_received = models.DecimalField(max_digits=18, decimal_places=3)
    quantity_rejected = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    rejection_reason = models.CharField(max_length=255, blank=True)

    def clean(self):
        super().clean()
        if self.quantity_received <= 0 or self.quantity_rejected < 0:
            raise ValidationError("Receipt quantities are invalid.")
        if self.receipt_id and self.purchase_order_item_id and self.receipt.purchase_order_id != self.purchase_order_item.purchase_order_id:
            raise ValidationError("Receipt item must belong to the receipt's purchase order.")


class SupplierBill(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        PART_PAID = "part_paid", "Partially paid"
        PAID = "paid", "Paid"
        VOID = "void", "Void"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="supplier_bills")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="bills")
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, null=True, blank=True, related_name="bills")
    bill_number = models.CharField(max_length=80)
    bill_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="RWF")
    total_amount = models.DecimalField(max_digits=16, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)

    def clean(self):
        super().clean()
        if self.supplier_id and self.supplier.supermarket_id != self.supermarket_id:
            raise ValidationError("Supplier bill supplier must belong to the same supermarket.")
        if self.total_amount < 0 or self.amount_paid < 0 or self.amount_paid > self.total_amount:
            raise ValidationError("Supplier bill amounts are invalid.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supplier", "bill_number"], name="unique_supplier_bill_number")]


class SupplierBillItem(BaseModel):
    bill = models.ForeignKey(SupplierBill, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=16, decimal_places=2)


class SupplierPayment(BaseModel):
    bill = models.ForeignKey(SupplierBill, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    payment_method = models.CharField(max_length=30)
    reference = models.CharField(max_length=120, blank=True)
    paid_at = models.DateTimeField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    notes = models.TextField(blank=True)


class SupplierReturn(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        SENT = "sent", "Sent to supplier"
        CREDITED = "credited", "Credited"
        CANCELLED = "cancelled", "Cancelled"

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="returns")
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.PROTECT, null=True, blank=True, related_name="supplier_returns")
    return_number = models.CharField(max_length=50, unique=True)
    reason = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)


class SupplierReturnItem(BaseModel):
    supplier_return = models.ForeignKey(SupplierReturn, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    reason = models.CharField(max_length=255, blank=True)
