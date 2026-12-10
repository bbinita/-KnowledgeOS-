from abc import ABC, abstractmethod
from collections.abc import Sequence


class EmbeddingError(Exception):
    """Raised when an embedding provider cannot produce vectors.

    `retryable` lets the ingestion task distinguish a transient provider or
    resource failure from a permanent configuration/content problem.
    """

    def __init__(self, message: str, *, retryable: bool = False):
        self.message = message
        self.retryable = retryable
        super().__init__(message)


class EmbeddingProvider(ABC):
    """Minimal contract the retrieval and ingestion code relies on.

    Documents and queries use separate methods even when the underlying model
    treats them identically. Some models (E5, BGE instruction variants) require
    different prefixes, and this is the seam where that belongs.
    """

    model_name: str
    dimensions: int

    @abstractmethod
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per input text, in the same order."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Return one vector for a search query."""
