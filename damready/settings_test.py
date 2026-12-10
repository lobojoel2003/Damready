"""Settings used by the test suite."""

import os

os.environ.setdefault("DAMREADY_SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("DAMREADY_SSL_REDIRECT", "0")
os.environ.setdefault("DAMREADY_SECURE_COOKIES", "0")
os.environ.setdefault("DAMREADY_TESTING", "1")
os.environ.setdefault("DAMREADY_PDF_BASEMAP", "0")

from damready.settings import *

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
DAMREADY_PDF_BASEMAP = False
DAMREADY_SITE_URL = "https://damready.test"
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
