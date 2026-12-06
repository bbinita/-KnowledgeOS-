"""Test settings: fast password hashing, throwaway media directory."""

import tempfile
from pathlib import Path

from .base import *  # noqa: F403,F401

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Keep uploads out of the developer media directory.
TEST_MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="knowledgeos-test-media-"))
MEDIA_ROOT = TEST_MEDIA_ROOT
DOCUMENTS_ROOT = TEST_MEDIA_ROOT / "documents"

CELERY_TASK_ALWAYS_EAGER = True
