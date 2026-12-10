"""Django settings for Damready.

Every deployment-specific value comes from the environment, so the same image
runs in development, CI and production. See ``.env.example`` for the full list.
"""

from __future__ import annotations

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DIR = Path(__file__).resolve().parent


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = env_bool("DAMREADY_DEBUG", False)

SECRET_KEY = env("DAMREADY_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or env_bool("DAMREADY_ALLOW_INSECURE_KEY"):
        SECRET_KEY = "django-insecure-development-key-do-not-use-in-production"  # noqa: S105
    else:
        raise ImproperlyConfigured("Set DAMREADY_SECRET_KEY (or DAMREADY_DEBUG=1 for local development).")

ALLOWED_HOSTS = env_list("DAMREADY_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
CSRF_TRUSTED_ORIGINS = env_list("DAMREADY_CSRF_TRUSTED_ORIGINS")

# Optional explicit library paths for GeoDjango (useful on macOS/Homebrew).
if env("GDAL_LIBRARY_PATH"):
    GDAL_LIBRARY_PATH = env("GDAL_LIBRARY_PATH")
if env("GEOS_LIBRARY_PATH"):
    GEOS_LIBRARY_PATH = env("GEOS_LIBRARY_PATH")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.humanize",
    "damready.core",
    "damready.dams",
    "damready.plans",
    "damready.inundation",
    "damready.upkeep",
    "damready.documents",
]

MIDDLEWARE = [
    "damready.core.middleware.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "damready.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [PACKAGE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "damready.core.context_processors.damready",
            ],
        },
    },
]

WSGI_APPLICATION = "damready.wsgi.application"

DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", "postgis://damready:damready@localhost:5432/damready"),
        conn_max_age=int(env("DAMREADY_DB_CONN_MAX_AGE", "60")),
    )
}
if DATABASES["default"]["ENGINE"] != "django.contrib.gis.db.backends.postgis":
    raise ImproperlyConfigured("Damready needs PostGIS: use a postgis:// DATABASE_URL.")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "core:dashboard"
LOGOUT_REDIRECT_URL = "core:home"

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("DAMREADY_TIME_ZONE", "America/Chicago")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [PACKAGE_DIR / "static"]
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_AUTOREFRESH = DEBUG
STATIC_ROOT = Path(env("DAMREADY_STATIC_ROOT", str(BASE_DIR / "staticfiles")))
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("DAMREADY_MEDIA_ROOT", str(BASE_DIR / "media")))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG or env_bool("DAMREADY_TESTING")
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# Uploaded flood-map packages from DSS-WISE Lite can be large.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DAMREADY_MAX_UPLOAD_MB = int(env("DAMREADY_MAX_UPLOAD_MB", "200"))

# Email: console in development, SMTP when DAMREADY_EMAIL_HOST is set.
EMAIL_HOST = env("DAMREADY_EMAIL_HOST", "")
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_PORT = int(env("DAMREADY_EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("DAMREADY_EMAIL_USER", "")
    EMAIL_HOST_PASSWORD = env("DAMREADY_EMAIL_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("DAMREADY_EMAIL_USE_TLS", True)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DAMREADY_FROM_EMAIL", "Damready <no-reply@localhost>")

# Absolute base URL used in emailed links (contact confirmations, reminders).
DAMREADY_SITE_URL = env("DAMREADY_SITE_URL", "http://localhost:8000").rstrip("/")

# Basemap used by the web map and the static maps in PDFs. The default is the
# public-domain USGS National Map topographic basemap.
DAMREADY_BASEMAP_URL = env(
    "DAMREADY_BASEMAP_URL",
    "https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}",
)
DAMREADY_BASEMAP_ATTRIBUTION = env("DAMREADY_BASEMAP_ATTRIBUTION", "USGS The National Map")
DAMREADY_BASEMAP_MAX_ZOOM = int(env("DAMREADY_BASEMAP_MAX_ZOOM", "16"))
# Fetch basemap tiles server-side for PDF maps. Disable on air-gapped hosts.
DAMREADY_PDF_BASEMAP = env_bool("DAMREADY_PDF_BASEMAP", True)
DAMREADY_TILE_CACHE_DIR = Path(env("DAMREADY_TILE_CACHE_DIR", str(BASE_DIR / ".tile-cache")))

# NID bulk CSV location used by ``manage.py import_nid --download``.
DAMREADY_NID_CSV_URL = env("DAMREADY_NID_CSV_URL", "https://nid.sec.usace.army.mil/api/nation/csv")

# Upkeep cadence.
DAMREADY_CONTACT_CONFIRM_DAYS = int(env("DAMREADY_CONTACT_CONFIRM_DAYS", "365"))
DAMREADY_CONTACT_RESEND_DAYS = int(env("DAMREADY_CONTACT_RESEND_DAYS", "14"))
DAMREADY_DRILL_REMINDER_DAYS = [int(d) for d in env_list("DAMREADY_DRILL_REMINDER_DAYS", "30,7,1")]

# Security hardening for production.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DAMREADY_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = env_bool("DAMREADY_SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("DAMREADY_SECURE_COOKIES", True)
    SECURE_HSTS_SECONDS = int(env("DAMREADY_HSTS_SECONDS", "0"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DAMREADY_HSTS_INCLUDE_SUBDOMAINS", False)
    SECURE_HSTS_PRELOAD = env_bool("DAMREADY_HSTS_PRELOAD", False)
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("DAMREADY_LOG_LEVEL", "INFO")},
    "loggers": {
        "django": {"handlers": ["console"], "level": env("DAMREADY_DJANGO_LOG_LEVEL", "WARNING"), "propagate": False},
        "fontTools": {"level": "WARNING"},
        "weasyprint": {"level": "ERROR"},
    },
}
