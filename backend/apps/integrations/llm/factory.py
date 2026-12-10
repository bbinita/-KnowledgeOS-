from functools import lru_cache

from django.conf import settings
from django.utils.module_loading import import_string

from .base import ChatProvider


@lru_cache(maxsize=1)
def get_chat_provider() -> ChatProvider:
    """Build the configured chat provider once per process."""
    return import_string(settings.RAG_CHAT_PROVIDER)()
