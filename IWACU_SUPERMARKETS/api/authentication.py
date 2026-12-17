from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from api.models import ApiToken


class BearerTokenAuthentication(BaseAuthentication):
    keyword = b"bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid Authorization header.")
        raw_token = parts[1].decode("utf-8")
        token_hash = ApiToken.hash_token(raw_token)
        token = ApiToken.objects.select_related("user").filter(token_hash=token_hash).first()
        if not token or not token.is_valid():
            raise AuthenticationFailed("Invalid or expired API token.")
        ApiToken.objects.filter(pk=token.pk).update(last_used_at=timezone.now())
        return (token.user, token)

    def authenticate_header(self, request):
        return "Bearer"
