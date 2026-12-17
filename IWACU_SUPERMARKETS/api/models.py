import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone
from supermarkets.models import BaseModel


class ApiToken(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens")
    name = models.CharField(max_length=100, default="Frontend session")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    @staticmethod
    def hash_token(raw_token):
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def issue(cls, user, name="Frontend session", days=14):
        raw = secrets.token_urlsafe(40)
        obj = cls.objects.create(
            user=user, name=name, token_hash=cls.hash_token(raw),
            expires_at=timezone.now() + timedelta(days=days),
        )
        return obj, raw

    def is_valid(self):
        return self.is_active and self.expires_at > timezone.now() and self.user.is_active
