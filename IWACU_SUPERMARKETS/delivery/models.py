from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from supermarkets.models import BaseModel, Supermarket, Branch
from marketplace.models import Order


class DeliveryZone(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="delivery_zones")
    name = models.CharField(max_length=120)
    province = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "name"], name="unique_delivery_zone_name")]

    def __str__(self):
        return f"{self.supermarket.business_name} - {self.name}"


class DeliveryFeeRule(BaseModel):
    zone = models.ForeignKey(DeliveryZone, on_delete=models.CASCADE, related_name="fee_rules")
    minimum_order = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    maximum_order = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    fee = models.DecimalField(max_digits=14, decimal_places=2)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.fee < 0 or self.minimum_order < 0:
            raise ValidationError("Delivery fee and minimum order cannot be negative.")
        if self.maximum_order is not None and self.maximum_order < self.minimum_order:
            raise ValidationError("Maximum order must not be below minimum order.")


class DeliveryPartner(BaseModel):
    class PartnerType(models.TextChoices):
        INTERNAL = "internal", "Internal"
        EXTERNAL = "external", "External"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, null=True, blank=True, related_name="delivery_partners")
    name = models.CharField(max_length=160)
    phone = models.CharField(max_length=25, blank=True)
    email = models.EmailField(blank=True)
    partner_type = models.CharField(max_length=12, choices=PartnerType.choices, default=PartnerType.EXTERNAL)
    is_active = models.BooleanField(default=True)


class Delivery(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ASSIGNED = "assigned", "Assigned"
        PICKED_UP = "picked_up", "Picked up"
        IN_TRANSIT = "in_transit", "In transit"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="delivery")
    zone = models.ForeignKey(DeliveryZone, on_delete=models.PROTECT, null=True, blank=True, related_name="deliveries")
    delivery_partner = models.ForeignKey(DeliveryPartner, on_delete=models.SET_NULL, null=True, blank=True, related_name="deliveries")
    delivery_number = models.CharField(max_length=60, unique=True)
    delivery_fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    estimated_delivery_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    recipient_name = models.CharField(max_length=160, blank=True)
    recipient_phone = models.CharField(max_length=25, blank=True)


class DeliveryAssignment(BaseModel):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="assignments")
    partner = models.ForeignKey(DeliveryPartner, on_delete=models.PROTECT, null=True, blank=True)
    employee = models.ForeignKey("supermarkets.Employee", on_delete=models.PROTECT, null=True, blank=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if bool(self.partner_id) == bool(self.employee_id):
            raise ValidationError("An assignment must specify exactly one delivery partner or employee.")


class DeliveryEvent(BaseModel):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=16, choices=Delivery.Status.choices)
    description = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
