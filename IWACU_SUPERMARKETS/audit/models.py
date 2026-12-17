from django.conf import settings
from django.db import models
from supermarkets.models import BaseModel, Supermarket

class AuditLog(BaseModel):
    class Scope(models.TextChoices):
        PLATFORM = 'platform', 'IWACU Platform'
        SUPERMARKET = 'supermarket', 'Supermarket'
        SYSTEM = 'system', 'System'
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_events'
    )
    actor_email = models.EmailField(blank=True)
    supermarket = models.ForeignKey(
        Supermarket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_events'
    )
    scope = models.CharField(max_length=20, choices=Scope.choices)
    action = models.CharField(max_length=120)
    target_type = models.CharField(max_length=150)
    target_id = models.CharField(max_length=100)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValueError("Audit records cannot be modified.")
        super().save(*args, **kwargs)
    def delete(self, *args, **kwargs):
        raise ValueError("Audit records cannot be deleted individually.")
    def __str__(self):
        return f'{self.action} - {self.actor_email}'
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['actor', 'created_at']),
            models.Index(fields=['supermarket', 'created_at']),
            models.Index(fields=['action', 'created_at']),
        ]
