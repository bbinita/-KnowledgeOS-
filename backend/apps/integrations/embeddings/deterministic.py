import hashlib
import math
import re
from collections.abc import Sequence

from django.conf import settings

from .base import EmbeddingProvider

TOKEN_RE = re.compile(r"[a-z0-9]+")


class DeterministicEmbeddingProvider(EmbeddingProvider):
    """Offline, deterministic lexical embedder for tests.

    This is deliberately **not** presented as an AI model. It is a hashed
    bag-of-words vectorizer: texts that share words get a higher cosine
    similarity. That property is what makes retrieval tests meaningful without
    downloading weights or making network calls.

    Production and development use `FastEmbedProvider`; this class is selected
    only by `config.settings.test`.
    """

    def __init__(self) -> None:
        self.model_name = settings.EMBEDDING_MODEL
        self.dimensions = settings.EMBEDDING_DIMENSIONS

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in TOKEN_RE.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % self.dimensions
            sign = 1.0 if (value >> 63) & 1 else -1.0
            # Sublinear term weighting keeps repeated words from dominating.
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            # An empty/punctuation-only text still needs a valid unit vector.
            vector[0] = 1.0
            return vector
        return [value / norm for value in vector]
