import logging
import time
from dataclasses import asdict

from django.db import transaction
from django.utils import timezone

from apps.integrations.embeddings import EmbeddingError, get_embedding_provider

from ..models import Document, DocumentChunk
from ..storage import document_storage
from .chunking import ChunkingConfig, chunk_document
from .extraction import ExtractionError, extract_document

logger = logging.getLogger("apps.documents.ingestion")


class IngestionError(Exception):
    """A failed ingestion with a user-safe message and retry semantics."""

    def __init__(self, message: str, *, retryable: bool = False):
        self.message = message
        self.retryable = retryable
        super().__init__(message)


def ingest_document_now(document_id: str, *, force: bool = False) -> Document:
    """Extract, chunk and embed one document.

    Claiming is a single conditional UPDATE, so two Celery workers receiving the
    same message cannot both process the document. A crash leaves the document
    in a processing state; `force=True` (or the reingest command) is the explicit
    recovery path.
    """
    document = Document.objects.select_related("workspace").filter(pk=document_id).first()
    if document is None:
        logger.warning("document.ingest.missing", extra={"document_id": str(document_id)})
        return None

    if document.status == Document.Status.READY and not force:
        logger.info("document.ingest.already_ready", extra={"document_id": str(document.id)})
        return document

    claim = (
        Document.objects.filter(pk=document.id)
        if force
        else Document.objects.filter(
            pk=document.id,
            status__in=[
                Document.Status.UPLOADED,
                Document.Status.QUEUED,
                Document.Status.FAILED,
            ],
        )
    )
    if not claim.update(status=Document.Status.EXTRACTING, error_message="", processed_at=None):
        document.refresh_from_db()
        logger.info(
            "document.ingest.not_claimed",
            extra={"document_id": str(document.id), "status": document.status},
        )
        return document

    started = time.perf_counter()
    try:
        document.refresh_from_db()
        extracted = extract_document(
            document_storage.path(document.storage_key), mime_type=document.mime_type
        )

        _set_status(document, Document.Status.CHUNKING)
        config = ChunkingConfig.from_settings()
        drafts = chunk_document(extracted, config)
        if not drafts:
            raise IngestionError("No indexable text was found in this document.")

        _set_status(document, Document.Status.EMBEDDING)
        provider = get_embedding_provider()
        vectors = provider.embed_documents([draft.content for draft in drafts])
        if len(vectors) != len(drafts):
            raise IngestionError(
                "The embedding provider returned an unexpected number of vectors.",
                retryable=True,
            )

        chunks = [
            DocumentChunk(
                document=document,
                workspace_id=document.workspace_id,
                chunk_index=draft.chunk_index,
                content=draft.content,
                token_count=draft.token_count,
                page_start=draft.page_start,
                page_end=draft.page_end,
                char_start=draft.char_start,
                char_end=draft.char_end,
                embedding=vector,
                embedding_model=provider.model_name,
                metadata={"extractor": extracted.metadata.get("extractor", "unknown")},
            )
            for draft, vector in zip(drafts, vectors, strict=True)
        ]

        with transaction.atomic():
            document.chunks.all().delete()
            DocumentChunk.objects.bulk_create(chunks, batch_size=100)
            Document.objects.filter(pk=document.id).update(
                status=Document.Status.READY,
                page_count=extracted.page_count,
                error_message="",
                processed_at=timezone.now(),
                metadata={
                    **(document.metadata or {}),
                    "extraction": extracted.metadata,
                    "chunking": asdict(config),
                    "chunk_count": len(chunks),
                    "embedding_model": provider.model_name,
                },
            )

        document.refresh_from_db()
        logger.info(
            "document.ingest.ready",
            extra={
                "document_id": str(document.id),
                "workspace_id": str(document.workspace_id),
                "chunks": len(chunks),
                "pages": document.page_count,
                "duration_ms": int((time.perf_counter() - started) * 1000),
            },
        )
        return document

    except (ExtractionError, EmbeddingError) as exc:
        _mark_failed(document, exc.message)
        raise IngestionError(exc.message, retryable=exc.retryable) from exc
    except IngestionError as exc:
        _mark_failed(document, exc.message)
        raise
    except Exception as exc:
        logger.exception(
            "document.ingest.unexpected_error", extra={"document_id": str(document.id)}
        )
        _mark_failed(document, "Ingestion failed unexpectedly. Check the worker logs.")
        raise IngestionError(
            "Ingestion failed unexpectedly. Check the worker logs.", retryable=True
        ) from exc


def _set_status(document: Document, status: str) -> None:
    document.status = status
    document.save(update_fields=["status", "updated_at"])


def _mark_failed(document: Document, message: str) -> None:
    safe_message = (message or "Ingestion failed.")[:2000]
    Document.objects.filter(
        pk=document.id,
        status__in=[
            Document.Status.EXTRACTING,
            Document.Status.CHUNKING,
            Document.Status.EMBEDDING,
        ],
    ).update(status=Document.Status.FAILED, error_message=safe_message)
    logger.warning(
        "document.ingest.failed",
        extra={"document_id": str(document.id), "reason": safe_message[:200]},
    )
