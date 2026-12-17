from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from supermarkets.models import BaseModel, Supermarket, Branch


class ProductCategory(BaseModel):
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="children")
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    image_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "Product categories"


class Brand(BaseModel):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    website = models.URLField(blank=True)
    logo_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ["name"]


class UnitOfMeasure(BaseModel):
    class MeasurementType(models.TextChoices):
        COUNT = "count", "Count"
        MASS = "mass", "Mass"
        VOLUME = "volume", "Volume"
        LENGTH = "length", "Length"
        OTHER = "other", "Other"

    name = models.CharField(max_length=80, unique=True)
    abbreviation = models.CharField(max_length=16, unique=True)
    measurement_type = models.CharField(max_length=12, choices=MeasurementType.choices, default=MeasurementType.COUNT)
    decimal_places = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.abbreviation})"


class TaxCategory(BaseModel):
    name = models.CharField(max_length=100, unique=True)
    code = models.SlugField(max_length=40, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class TaxRate(BaseModel):
    category = models.ForeignKey(TaxCategory, on_delete=models.PROTECT, related_name="rates")
    rate = models.DecimalField(max_digits=7, decimal_places=4)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.rate < 0:
            raise ValidationError("Tax rate cannot be negative.")
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError("Tax rate end date cannot precede its start date.")

    class Meta:
        ordering = ["-effective_from"]
        constraints = [models.UniqueConstraint(fields=["category", "effective_from"], name="unique_tax_rate_effective_date")]


class Product(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    category = models.ForeignKey(ProductCategory, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, on_delete=models.SET_NULL, null=True, blank=True, related_name="products")
    tax_category = models.ForeignKey(TaxCategory, on_delete=models.PROTECT, null=True, blank=True, related_name="products")
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    is_global = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_products")

    def __str__(self):
        return self.name

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["status", "category"])]


class ProductVariant(BaseModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    unit = models.ForeignKey(UnitOfMeasure, on_delete=models.PROTECT, related_name="variants")
    variant_name = models.CharField(max_length=120, blank=True)
    barcode = models.CharField(max_length=80, unique=True, null=True, blank=True)
    manufacturer_sku = models.CharField(max_length=80, blank=True)
    package_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=1)
    net_weight = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    attributes = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.product.name} {self.variant_name}".strip()

    class Meta:
        ordering = ["product__name", "variant_name"]
        indexes = [models.Index(fields=["product", "is_active"])]


class ProductAttribute(BaseModel):
    name = models.CharField(max_length=100, unique=True)
    code = models.SlugField(max_length=100, unique=True)
    data_type = models.CharField(max_length=20, default="text")

    def __str__(self):
        return self.name


class ProductAttributeValue(BaseModel):
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, related_name="attribute_values")
    attribute = models.ForeignKey(ProductAttribute, on_delete=models.PROTECT, related_name="values")
    value = models.CharField(max_length=255)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["variant", "attribute"], name="unique_variant_attribute")]


class ProductImage(BaseModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image_url = models.URLField(max_length=1000)
    alt_text = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_order"]


class TenantProduct(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        DISCONTINUED = "discontinued", "Discontinued"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="tenant_products")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT, related_name="tenant_products")
    seller_sku = models.CharField(max_length=80, blank=True)
    purchase_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="tenant_products_created")

    def __str__(self):
        return f"{self.supermarket.business_name}: {self.variant}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["supermarket", "variant"], name="unique_tenant_product_variant"),
            models.UniqueConstraint(fields=["supermarket", "seller_sku"], condition=~Q(seller_sku=""), name="unique_tenant_seller_sku"),
        ]


class BranchListing(BaseModel):
    tenant_product = models.ForeignKey(TenantProduct, on_delete=models.PROTECT, related_name="branch_listings")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="product_listings")
    selling_price = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    online_available = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.tenant_product_id and self.branch_id and self.tenant_product.supermarket_id != self.branch.supermarket_id:
            raise ValidationError("Product and branch must belong to the same supermarket.")
        if self.selling_price < 0:
            raise ValidationError("Selling price cannot be negative.")

    @property
    def available_quantity(self):
        return sum((balance.available_quantity for balance in self.stock_balances.all()), start=0)

    def __str__(self):
        return f"{self.tenant_product.variant} at {self.branch.branch_name}"

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant_product", "branch"], name="unique_product_listing_per_branch")]
        indexes = [models.Index(fields=["branch", "is_active", "online_available"])]


class PriceHistory(BaseModel):
    listing = models.ForeignKey(BranchListing, on_delete=models.PROTECT, related_name="price_history")
    old_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    new_price = models.DecimalField(max_digits=14, decimal_places=2)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
