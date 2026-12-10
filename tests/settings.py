"""Settings for the test suite: production settings with fast, isolated defaults."""

import os
import tempfile

os.environ.setdefault("JUDGEROOM_ALLOW_INSECURE_KEY", "1")

from judgeroom.settings import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEDIA_ROOT = tempfile.mkdtemp(prefix="judgeroom-test-media-")
STATIC_ROOT = tempfile.mkdtemp(prefix="judgeroom-test-static-")
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
LOGGING = {"version": 1, "disable_existing_loggers": False}
