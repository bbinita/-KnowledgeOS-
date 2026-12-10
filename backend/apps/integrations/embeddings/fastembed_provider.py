import logging
import threading
from collections.abc import Sequence

from django.conf import settings

from .base import EmbeddingError, EmbeddingProvider

logger = logging.getLogger("apps.integrations.embeddings")


class FastEmbedProvider(EmbeddingProvider):
    """Local ONNX embeddings through `fastembed`.

    Why this adapter instead of a hosted embedding API:
      - document text never leaves the machine;
      - no per-token cost;
      - no network dependency during ingestion.

    Why fastembed instead of sentence-transformers: it runs the same
    `BAAI/bge-small-en-v1.5` weights through ONNX Runtime, avoiding a multi-GB
    PyTorch install on a CPU-only development machine.
    """

    def __init__(self) -> None:
        self.model_name = settings.EMBEDDING_MODEL
        self.dimensions = settings.EMBEDDING_DIMENSIONS
        self._model = None
        self._lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        from fastembed import TextEmbedding

                        logger.info(
                            "embedding.model.loading",
                            extra={
                                "model": self.model_name,
                                "cache_dir": settings.EMBEDDING_CACHE_DIR,
                            },
                        )
                        self._model = TextEmbedding(
                            model_name=self.model_name,
                            cache_dir=settings.EMBEDDING_CACHE_DIR,
                            threads=min(8, settings.EMBEDDING_BATCH_SIZE),
                        )
                    except Exception as exc:  # pragma: no cover - depends on local model files
                        raise EmbeddingError(
                            "Could not load the local embedding model. Run "
                            '`uv run python -c "from fastembed import TextEmbedding; '
                            "TextEmbedding('BAAI/bge-small-en-v1.5')\"` once to download it.",
                            retryable=True,
                        ) from exc
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        try:
            with self._lock:
                vectors = list(
                    model.embed(
                        list(texts),
                        batch_size=settings.EMBEDDING_BATCH_SIZE,
                    )
                )
        except Exception as exc:  # pragma: no cover - native runtime failure
            raise EmbeddingError(
                "The embedding model failed to encode text.", retryable=True
            ) from exc

        result = [vector.tolist() for vector in vectors]
        self._validate(result, expected=len(texts))
        return result

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def _validate(self, vectors: list[list[float]], *, expected: int) -> None:
        if len(vectors) != expected:
            raise EmbeddingError(
                f"Embedding provider returned {len(vectors)} vectors for {expected} inputs."
            )
        for vector in vectors:
            if len(vector) != self.dimensions:
                raise EmbeddingError(
                    f"Embedding provider returned dimension {len(vector)}, "
                    f"expected {self.dimensions}."
                )
