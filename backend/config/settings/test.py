"""Test settings: fast password hashing, throwaway media directory."""

import tempfile
from pathlib import Path

from .base import *  # noqa: F403,F401

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Tests never request collected static assets, and there is no build step, so
# skip WhiteNoise rather than warning about a missing staticfiles directory.
MIDDLEWARE = [item for item in MIDDLEWARE if "whitenoise" not in item]  # noqa: F405

# Keep uploads out of the developer media directory.
TEST_MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="knowledgeos-test-media-"))
MEDIA_ROOT = TEST_MEDIA_ROOT
DOCUMENTS_ROOT = TEST_MEDIA_ROOT / "documents"

CELERY_TASK_ALWAYS_EAGER = True

# Throttle counters live in-process during tests; no Redis is required.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "knowledgeos-tests",
    }
}

# Tests must never download a model or call a network API. The deterministic
# provider is a lexical hashing embedder: it is not an AI model, it simply gives
# reproducible vectors whose cosine similarity reflects shared words.
EMBEDDING_PROVIDER = "apps.integrations.embeddings.deterministic.DeterministicEmbeddingProvider"
EMBEDDING_MODEL = "deterministic-test-embedder"
EMBEDDING_DIMENSIONS = 384
EMBEDDING_BATCH_SIZE = 8

# Ingestion is exercised directly (or through an eager task) in tests. Upload
# tests should not depend on a broker or on the frozen PDF fixture being valid.
INGEST_ON_UPLOAD = False
RAG_MIN_SIMILARITY = 0.0
RAG_TOP_K = 4
