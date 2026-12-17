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
    category = models.CharField(max_length=100, default='General merchandise')
    opening_hours = models.CharField(max_length=180, blank=True)
    listing_management = models.CharField(
        max_length=20,
        choices=[('business', 'Managed by business'), ('iwacu', 'Managed by Iwacu')],
        default='business',
    )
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
    opening_hours = models.CharField(max_length=180, blank=True)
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


class Product(BaseModel):
    supermarket = models.ForeignKey(
        Supermarket, on_delete=models.CASCADE, related_name='products'
    )
    branch = models.ForeignKey(
        Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='products'
    )
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=180)
    category = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    unit_label = models.CharField(max_length=100, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    stock_quantity = models.PositiveIntegerField(default=0)
    image_url = models.URLField(blank=True)
    is_published = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.name} - {self.supermarket.business_name}'

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['supermarket', 'slug'], name='unique_product_slug_per_business'
            )
        ]


class Order(BaseModel):
    class Status(models.TextChoices):
        RECEIVED = 'received', 'Received'
        ACCEPTED = 'accepted', 'Accepted'
        CANCELLED = 'cancelled', 'Cancelled'

    class PaymentMethod(models.TextChoices):
        MOBILE_MONEY = 'mobile_money', 'Mobile Money'
        BANK_CARD = 'bank_card', 'Bank card'
        CASH_ON_DELIVERY = 'cash_on_delivery', 'Cash on delivery'

    reference = models.CharField(max_length=24, unique=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='marketplace_orders'
    )
    customer_name = models.CharField(max_length=180)
    customer_email = models.EmailField(blank=True)
    customer_phone = models.CharField(max_length=20)
    delivery_address = models.CharField(max_length=255, blank=True)
    payment_method = models.CharField(max_length=24, choices=PaymentMethod.choices)
    payment_status = models.CharField(max_length=20, default='unpaid')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED)
    total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return self.reference

    class Meta:
        ordering = ['-created_at']


class OrderItem(BaseModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    supermarket = models.ForeignKey(
        Supermarket, on_delete=models.PROTECT, related_name='order_items'
    )
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='order_items')
    product_name = models.CharField(max_length=180)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()

    def __str__(self):
        return f'{self.quantity} × {self.product_name} ({self.order.reference})'

    class Meta:
        ordering = ['created_at']


class ProductRequest(BaseModel):
    class Fulfillment(models.TextChoices):
        DELIVERY = 'delivery', 'Delivery'
        PICKUP = 'pickup', 'Store pickup'

    reference = models.CharField(max_length=24, unique=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='product_requests'
    )
    product_name = models.CharField(max_length=180)
    category = models.CharField(max_length=100)
    quantity = models.CharField(max_length=80)
    fulfillment = models.CharField(max_length=20, choices=Fulfillment.choices)
    preferred_window = models.CharField(max_length=80, blank=True)
    fulfillment_note = models.CharField(max_length=255)
    status = models.CharField(
        max_length=24,
        choices=[('received', 'Received'), ('reviewing', 'Reviewing'), ('fulfilled', 'Fulfilled'), ('closed', 'Closed')],
        default='received',
    )

    def __str__(self):
        return f'{self.reference} · {self.product_name}'

    class Meta:
        ordering = ['-created_at']
