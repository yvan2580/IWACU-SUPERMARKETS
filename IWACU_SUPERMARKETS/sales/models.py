from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from supermarkets.models import BaseModel, Branch, Employee
from marketplace.models import Order


class CashRegister(BaseModel):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="cash_registers")
    name = models.CharField(max_length=100)
    register_code = models.CharField(max_length=40)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch", "register_code"], name="unique_register_code_per_branch")]

    def __str__(self):
        return f"{self.branch.branch_name} - {self.name}"


class RegisterSession(BaseModel):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        REVIEWED = "reviewed", "Reviewed"

    register = models.ForeignKey(CashRegister, on_delete=models.PROTECT, related_name="sessions")
    opened_by = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="register_sessions_opened")
    closed_by = models.ForeignKey(Employee, on_delete=models.PROTECT, null=True, blank=True, related_name="register_sessions_closed")
    opening_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    closing_cash = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    expected_cash = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)

    def clean(self):
        super().clean()
        if self.opened_by_id and self.register_id and self.opened_by.membership.supermarket_id != self.register.branch.supermarket_id:
            raise ValidationError("Cashier and register must belong to the same supermarket.")
        if self.opening_cash < 0:
            raise ValidationError("Opening cash cannot be negative.")

    class Meta:
        indexes = [models.Index(fields=["register", "status"])]


class CashMovement(BaseModel):
    class MovementType(models.TextChoices):
        CASH_IN = "cash_in", "Cash in"
        CASH_OUT = "cash_out", "Cash out"
        FLOAT = "float", "Opening float"

    session = models.ForeignKey(RegisterSession, on_delete=models.PROTECT, related_name="cash_movements")
    movement_type = models.CharField(max_length=12, choices=MovementType.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.CharField(max_length=255)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)

    def clean(self):
        super().clean()
        if self.amount <= 0:
            raise ValidationError("Cash movement amount must be positive.")


class SaleRecord(BaseModel):
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="pos_record")
    register_session = models.ForeignKey(RegisterSession, on_delete=models.PROTECT, related_name="sales")
    receipt_number = models.CharField(max_length=60, unique=True)
    cashier = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="sales_processed")
    issued_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.order_id and self.order.source != Order.Source.POS:
            raise ValidationError("SaleRecord must reference a POS order.")
        if self.register_session_id and self.order_id and self.register_session.register.branch_id != self.order.branch_id:
            raise ValidationError("Register session branch must match the order branch.")
