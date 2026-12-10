import logging

from celery import shared_task
from django.conf import settings
from django.db import transaction

from .ingestion.pipeline import IngestionError, ingest_document_now
from .models import Document

logger = logging.getLogger("apps.documents.tasks")


@shared_task(bind=True, max_retries=2, default_retry_delay=10)
def ingest_document(self, document_id: str, force: bool = False):
    """Run the ingestion pipeline with bounded retries.

    Parse/content failures are terminal and are not retried; provider or runtime
    failures are retried with backoff. The document row records the final state
    either way, so the UI never has to infer success from a silent task.
    """
    try:
        document = ingest_document_now(document_id, force=force)
        return {
            "document_id": str(document_id),
            "status": getattr(document, "status", None),
        }
    except IngestionError as exc:
        if exc.retryable and self.request.retries < self.max_retries:
            countdown = min(60, 5 * (self.request.retries + 1))
            logger.warning(
                "document.ingest.retrying",
                extra={
                    "document_id": str(document_id),
                    "attempt": self.request.retries + 1,
                    "countdown": countdown,
                },
            )
            raise self.retry(exc=exc, countdown=countdown) from exc
        logger.error(
            "document.ingest.giving_up",
            extra={"document_id": str(document_id), "reason": exc.message[:200]},
        )
        raise


def enqueue_ingestion(document_id) -> None:
    """Queue ingestion after the upload transaction commits.

    The upload response should not wait for a broker round-trip, and a worker
    must never see a document row that was rolled back. `transaction.on_commit`
    gives both guarantees.
    """
    if not settings.INGEST_ON_UPLOAD:
        return

    Document.objects.filter(pk=document_id).update(status=Document.Status.QUEUED)

    def dispatch():
        try:
            ingest_document.delay(str(document_id))
        except Exception:
            logger.exception(
                "document.ingest.enqueue_failed", extra={"document_id": str(document_id)}
            )
            Document.objects.filter(pk=document_id).update(
                status=Document.Status.FAILED,
                error_message="Could not queue ingestion. Is the Celery worker running?",
            )

    transaction.on_commit(dispatch)
