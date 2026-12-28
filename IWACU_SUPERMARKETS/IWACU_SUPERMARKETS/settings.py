import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Development fallback only. Set IWACU_SECRET_KEY in the deployment environment.
SECRET_KEY = os.environ.get("IWACU_SECRET_KEY", "dev-only-change-this-key-before-deployment")
DEBUG = os.environ.get("IWACU_DEBUG", "1").lower() in {"1", "true", "yes", "on"}
ALLOWED_HOSTS = [host.strip() for host in os.environ.get("IWACU_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "supermarkets",
    "access_control",
    "audit",
    "catalog",
    "inventory",
    "procurement",
    "marketplace",
    "sales",
    "payments",
    "delivery",
    "customers",
    "hr",
    "accounting",
    "platform_ops",
    "communications",
    "support",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "api.middleware.CorsAllowedOriginsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "IWACU_SUPERMARKETS.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "IWACU_SUPERMARKETS.wsgi.application"
ASGI_APPLICATION = "IWACU_SUPERMARKETS.asgi.application"

# SQLite is the only configured database in this project.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20},
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Kigali"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

EMAIL_BACKEND = os.environ.get("IWACU_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.environ.get("IWACU_DEFAULT_FROM_EMAIL", "noreply@iwacu.local")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "api.authentication.BearerTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

# Same-site frontend deployment is easiest. Configure CORS/CSRF explicitly if frontend
# and backend are hosted on different origins; do not use wildcard credentialed CORS.
_default_cors = "http://127.0.0.1:5500,http://localhost:5500,https://yvan2580.github.io" if DEBUG else ""
CORS_ALLOWED_ORIGINS = [
    value.strip()
    for value in os.environ.get("IWACU_CORS_ALLOWED_ORIGINS", _default_cors).split(",")
    if value.strip() and value.strip() != "*"
]
CSRF_TRUSTED_ORIGINS = [value.strip() for value in os.environ.get("IWACU_CSRF_TRUSTED_ORIGINS", "").split(",") if value.strip()]

# Keep the production password hasher unchanged, but use a fast hasher during
# Django's automated test command to avoid spending test time on PBKDF2 work.
# This branch is active only for `python manage.py test`.
import sys as _sys
if "test" in _sys.argv:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
