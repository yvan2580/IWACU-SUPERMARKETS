from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from supermarkets.models import BaseModel, Employee, Supermarket, Branch


class EmployeeContract(BaseModel):
    class ContractType(models.TextChoices):
        PERMANENT = "permanent", "Permanent"
        FIXED_TERM = "fixed_term", "Fixed term"
        CASUAL = "casual", "Casual"
        INTERN = "intern", "Internship"

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="contracts")
    contract_type = models.CharField(max_length=16, choices=ContractType.choices)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    base_salary = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")
    document_url = models.URLField(blank=True)
    is_current = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        if self.base_salary < 0:
            raise ValidationError("Base salary cannot be negative.")
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError("Contract end date cannot precede start date.")


class WorkShift(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.CASCADE, related_name="work_shifts")
    name = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "name"], name="unique_shift_name_per_supermarket")]


class EmployeeShiftAssignment(BaseModel):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="shift_assignments")
    shift = models.ForeignKey(WorkShift, on_delete=models.PROTECT, related_name="assignments")
    work_date = models.DateField()
    status = models.CharField(max_length=16, default="scheduled")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "work_date", "shift"], name="unique_employee_shift_date")]


class AttendanceRecord(BaseModel):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        LATE = "late", "Late"
        ABSENT = "absent", "Absent"
        HALF_DAY = "half_day", "Half day"

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="attendance_records")
    work_date = models.DateField()
    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PRESENT)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    def clean(self):
        super().clean()
        if self.check_in and self.check_out and self.check_out < self.check_in:
            raise ValidationError("Check-out cannot be earlier than check-in.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["employee", "work_date"], name="unique_employee_attendance_per_day")]


class LeaveType(BaseModel):
    supermarket = models.ForeignKey(Supermarket, on_delete=models.CASCADE, related_name="leave_types")
    name = models.CharField(max_length=100)
    annual_allowance_days = models.PositiveSmallIntegerField(default=0)
    is_paid = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "name"], name="unique_leave_type_per_supermarket")]


class LeaveRequest(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    def clean(self):
        super().clean()
        if self.end_date < self.start_date:
            raise ValidationError("Leave end date cannot precede start date.")
        if self.employee_id and self.leave_type_id and self.employee.membership.supermarket_id != self.leave_type.supermarket_id:
            raise ValidationError("Leave type must belong to the employee's supermarket.")


class PayrollRun(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.PROTECT, related_name="payroll_runs")
    period_start = models.DateField()
    period_end = models.DateField()
    payment_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="payroll_runs_prepared")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="payroll_runs_approved")

    def clean(self):
        super().clean()
        if self.period_end < self.period_start:
            raise ValidationError("Payroll period end cannot precede its start.")


class PayrollComponent(BaseModel):
    class ComponentType(models.TextChoices):
        EARNING = "earning", "Earning"
        DEDUCTION = "deduction", "Deduction"

    supermarket = models.ForeignKey(Supermarket, on_delete=models.CASCADE, related_name="payroll_components")
    name = models.CharField(max_length=100)
    component_type = models.CharField(max_length=10, choices=ComponentType.choices)
    is_taxable = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supermarket", "name"], name="unique_payroll_component_per_supermarket")]


class PayrollItem(BaseModel):
    payroll_run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="items")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="payroll_items")
    gross_salary = models.DecimalField(max_digits=14, decimal_places=2)
    total_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    net_salary = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="RWF")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["payroll_run", "employee"], name="unique_employee_payroll_run")]


class PayrollItemComponent(BaseModel):
    payroll_item = models.ForeignKey(PayrollItem, on_delete=models.CASCADE, related_name="components")
    component = models.ForeignKey(PayrollComponent, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)
