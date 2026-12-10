import logging

from celery import shared_task

from .services import refresh_summary

logger = logging.getLogger("apps.conversations")


@shared_task(name="apps.conversations.refresh_conversation_summary")
def refresh_conversation_summary(conversation_id: str) -> dict:
    """Fold older conversation turns into the rolling summary.

    The task is idempotent: it only processes messages above `summary_seq` and
    stops at the recent-window boundary. A provider failure leaves the previous
    summary in place and returns a `failed` status instead of retrying forever.
    """
    return refresh_summary(conversation_id)
