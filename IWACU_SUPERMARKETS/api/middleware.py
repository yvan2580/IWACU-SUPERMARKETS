from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import patch_vary_headers


class CorsAllowedOriginsMiddleware:
    """Allow explicitly configured frontend origins without wildcard credentials."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin", "")
        allowed = bool(origin) and origin in getattr(settings, "CORS_ALLOWED_ORIGINS", [])
        if request.method == "OPTIONS" and allowed:
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = (
                "Content-Type, Authorization, Idempotency-Key, "
                "X-Supermarket-Membership, X-Supermarket-ID"
            )
            patch_vary_headers(response, ["Origin"])
        return response
