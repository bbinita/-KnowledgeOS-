import logging

from celery import shared_task

from apps.integrations.llm import LLMError

from .generation import (
    ResearchGenerationError,
    generate_document_brief,
    generate_research_report,
)

logger = logging.getLogger("apps.research")

MAX_RETRIES = 2


@shared_task(bind=True, max_retries=MAX_RETRIES)
def generate_document_brief_task(self, brief_id: str) -> dict:
    try:
        brief = generate_document_brief(brief_id)
        return {"brief_id": str(brief.id), "status": brief.status}
    except LLMError as exc:
        if exc.retryable and self.request.retries < MAX_RETRIES:
            logger.warning(
                "research.brief.retry",
                extra={"brief_id": brief_id, "attempt": self.request.retries + 1},
            )
            raise self.retry(countdown=5 * (self.request.retries + 1)) from exc
        return {"brief_id": brief_id, "status": "failed", "error": exc.message}
    except ResearchGenerationError as exc:
        return {"brief_id": brief_id, "status": "failed", "error": exc.message}


@shared_task(bind=True, max_retries=MAX_RETRIES)
def generate_research_report_task(self, report_id: str) -> dict:
    try:
        report = generate_research_report(report_id)
        return {"report_id": str(report.id), "status": report.status}
    except LLMError as exc:
        if exc.retryable and self.request.retries < MAX_RETRIES:
            logger.warning(
                "research.report.retry",
                extra={"report_id": report_id, "attempt": self.request.retries + 1},
            )
            raise self.retry(countdown=5 * (self.request.retries + 1)) from exc
        return {"report_id": report_id, "status": "failed", "error": exc.message}
    except ResearchGenerationError as exc:
        return {"report_id": report_id, "status": "failed", "error": exc.message}
