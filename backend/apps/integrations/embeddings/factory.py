from functools import lru_cache

from django.conf import settings
from django.utils.module_loading import import_string

from .base import EmbeddingError, EmbeddingProvider


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    """Instantiate the configured provider once per process.

    Loading a local model is expensive (hundreds of MB and several seconds), so
    the instance is cached. Celery prefork workers each get their own copy,
    which is the correct isolation boundary for native libraries.
    """
    provider_class = import_string(settings.EMBEDDING_PROVIDER)
    provider = provider_class()
    if provider.dimensions != settings.EMBEDDING_DIMENSIONS:
        raise EmbeddingError(
            "Embedding dimension mismatch: provider reports "
            f"{provider.dimensions}, settings expect {settings.EMBEDDING_DIMENSIONS}."
        )
    return provider
