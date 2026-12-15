from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from supermarkets.models import BaseModel,Supermarket,TenantMembership

class Role(BaseModel):
    class Scope(models.TextChoices):
        PLATFORM = 'platform', 'IWACU Platform'
        SUPERMARKET = 'supermarket', 'Supermarket'
    supermarket = models.ForeignKey(
        Supermarket,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='access_roles'
    )
    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=100)
    description = models.TextField(blank=True)
    scope = models.CharField(max_length=20, choices=Scope.choices)
    is_system_role = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField(
        'AccessPermission',
        through='RolePermission',
        related_name='roles',
        blank=True
    )
    def clean(self):
        if self.scope == self.Scope.PLATFORM and self.supermarket_id:
            raise ValidationError(
                "Platform roles cannot belong to a supermarket."
            )
        if self.scope == self.Scope.SUPERMARKET and not self.supermarket_id:
            raise ValidationError(
                "Supermarket roles must belong to a supermarket."
            )
    def __str__(self):
        return self.name
    class Meta:
        ordering = ['scope', 'name']

        constraints = [
            models.UniqueConstraint(
                fields=['code'],
                condition=Q(scope='platform'),
                name='unique_platform_role_code'
            ),

            models.UniqueConstraint(
                fields=['supermarket', 'code'],
                condition=Q(scope='supermarket'),
                name='unique_supermarket_role_code'
            )
        ]

class AccessPermission(BaseModel):
    class Scope(models.TextChoices):
        PLATFORM = 'platform', 'IWACU Platform'
        SUPERMARKET = 'supermarket', 'Supermarket'
    code = models.CharField(max_length=120, unique=True)
    name = models.CharField(max_length=120)
    module = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    scope = models.CharField(max_length=20, choices=Scope.choices)
    is_active = models.BooleanField(default=True)
    def __str__(self):
        return self.code
    class Meta:
        ordering = ['module', 'name']

class RolePermission(BaseModel):
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        related_name='permission_assignments'
    )
    permission = models.ForeignKey(
        AccessPermission,
        on_delete=models.PROTECT,
        related_name='role_assignments'
    )
    def clean(self):
        if self.role_id and self.permission_id:
            if self.role.scope != self.permission.scope:
                raise ValidationError(
                    "Role and permission must have the same scope."
                )
    def __str__(self):
        return f'{self.role.name} - {self.permission.code}'
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['role', 'permission'],
                name='unique_permission_per_role'
            )
        ]

class MembershipRole(BaseModel):
    membership = models.ForeignKey(
        TenantMembership,
        on_delete=models.CASCADE,
        related_name='assigned_roles'
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name='supermarket_members'
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_membership_roles'
    )
    is_active = models.BooleanField(default=True)
    def clean(self):
        if self.membership_id and self.role_id:
            if self.role.scope != Role.Scope.SUPERMARKET:
                raise ValidationError(
                    "Only supermarket roles can be assigned to memberships."
                )

            if self.membership.supermarket_id != self.role.supermarket_id:
                raise ValidationError(
                    "The role must belong to the member's supermarket."
                )
    def __str__(self):
        return f'{self.membership.user.email} - {self.role.name}'
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['membership', 'role'],
                name='unique_membership_role'
            )
        ]

class PlatformUserRole(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='platform_roles'
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name='platform_members'
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_platform_roles'
    )
    is_active = models.BooleanField(default=True)
    def clean(self):
        if self.role_id and self.role.scope != Role.Scope.PLATFORM:
            raise ValidationError(
                "Only platform roles can be assigned to platform users."
            )
    def __str__(self):
        return f'{self.user.email} - {self.role.name}'
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'role'],
                name='unique_platform_user_role'
            )
        ]