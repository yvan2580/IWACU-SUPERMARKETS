from django.db import models
import uuid
from django.db import models
from django.db.models import Q
from django.conf import settings
from django.core.exceptions import ValidationError

class BaseModel(models.Model):

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        abstract = True

class Supermarket(BaseModel):

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending Approval'
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'
        CLOSED = 'closed', 'Closed'

    business_name = models.CharField(max_length=180)
    legal_name = models.CharField(max_length=200, blank=True)
    slug = models.SlugField(max_length=180, unique=True)
    registration_number = models.CharField(max_length=80, unique=True, null=True, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    website = models.URLField(blank=True)
    description = models.TextField(blank=True)
    default_currency = models.CharField(max_length=3, default='RWF')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    
    def __str__(self):
        return self.business_name
    
    class Meta:
        ordering = ['business_name']
        verbose_name = 'Supermarket'
        verbose_name_plural = 'Supermarkets'

class Branch(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'
        TEMPORARILY_CLOSED = 'temporarily_closed', 'Temporarily Closed'
    supermarket = models.ForeignKey(Supermarket, on_delete=models.CASCADE, related_name='branches')
    branch_name = models.CharField(max_length=150)
    branch_code = models.CharField(max_length=30)
    phone_number = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    country = models.CharField(max_length=100, default='Rwanda', editable=False)
    province = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    cell = models.CharField(max_length=100, blank=True)
    village = models.CharField(max_length=100, blank=True)
    street_address = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_headquarters = models.BooleanField(default=False)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.ACTIVE)

    def __str__(self):
        return f'{self.supermarket.business_name} - {self.branch_name}'

    class Meta:
        ordering = ['supermarket__business_name', 'branch_name']

        constraints = [
            models.UniqueConstraint(
                fields=['supermarket', 'branch_code'],
                name='unique_branch_code_per_supermarket'
            ),

            models.UniqueConstraint(
                fields=['supermarket'],
                condition=Q(is_headquarters=True),
                name='one_headquarters_per_supermarket'
            )
        ]

class TenantMembership(BaseModel):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'
        REVOKED = 'revoked', 'Revoked'
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE, 
        related_name='supermarket_memberships')
    supermarket = models.ForeignKey(
        Supermarket,
        on_delete=models.CASCADE,
        related_name='memberships'
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_supermarket_invitations'
    )
    joined_at = models.DateTimeField(
        null=True,
        blank=True
    )
    def __str__(self):
        return f'{self.user.email} - {self.supermarket.business_name}'
    class Meta:
        ordering = ['supermarket__business_name', 'user__email']

        constraints = [
            models.UniqueConstraint(
                fields=['user', 'supermarket'],
                name='unique_user_supermarket_membership'
            )
        ]

class Department(BaseModel):
    supermarket = models.ForeignKey(Supermarket,on_delete=models.CASCADE, related_name='departments')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self):
        return self.name
    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['supermarket', 'name'],
                name='unique_department_per_supermarket'
            )
        ]

class JobPosition(BaseModel):
    supermarket = models.ForeignKey(Supermarket,on_delete=models.CASCADE,related_name='job_positions')
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self):
        return self.title
    class Meta:
        ordering = ['title']
        constraints = [
            models.UniqueConstraint(
                fields=['supermarket', 'title'],
                name='unique_position_per_supermarket'
            )
        ]

class Employee(BaseModel):

    class EmploymentType(models.TextChoices):
        FULL_TIME = 'full_time', 'Full Time'
        PART_TIME = 'part_time', 'Part Time'
        CONTRACT = 'contract', 'Contract'
        TEMPORARY = 'temporary', 'Temporary'
    class EmploymentStatus(models.TextChoices):
        ACTIVE = 'active', 'Active'
        ON_LEAVE = 'on_leave', 'On Leave'
        SUSPENDED = 'suspended', 'Suspended'
        TERMINATED = 'terminated', 'Terminated'
    membership = models.OneToOneField(
        TenantMembership,
        on_delete=models.PROTECT,
        related_name='employee'
    )
    employee_number = models.CharField(max_length=50, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='employees'
    )
    position = models.ForeignKey(
        JobPosition,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='employees'
    )
    hire_date = models.DateField()
    employment_type = models.CharField(
        max_length=20,
        choices=EmploymentType.choices,
        default=EmploymentType.FULL_TIME
    )
    employment_status = models.CharField(
        max_length=20,
        choices=EmploymentStatus.choices,
        default=EmploymentStatus.ACTIVE
    )
    def __str__(self):
        return f'{self.employee_number} - {self.membership.user.email}'
    class Meta:
        ordering = ['employee_number']

class EmployeeBranchAssignment(BaseModel):

    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name='branch_assignments'
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name='employee_assignments'
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    is_primary = models.BooleanField(default=False)
    def clean(self):
        if (
            self.employee_id
            and self.branch_id
            and self.employee.membership.supermarket_id
            != self.branch.supermarket_id
        ):
            raise ValidationError(
                "Employee and branch must belong to the same supermarket."
            )
    def __str__(self):
        return (
            f'{self.employee.employee_number} - '
            f'{self.branch.branch_name}'
        )
    class Meta:
        ordering = ['-start_date']