import logging

from celery import shared_task

from .services import AgentRunError, execute_agent_run

logger = logging.getLogger("apps.agent")

MAX_RETRIES = 1


@shared_task(bind=True, max_retries=MAX_RETRIES)
def run_agent_task(self, run_id: str) -> dict:
    try:
        run = execute_agent_run(run_id)
        return {"run_id": str(run.id), "status": run.status}
    except AgentRunError as exc:
        logger.warning("agent.missing", extra={"run_id": run_id, "error": exc.message})
        return {"run_id": run_id, "status": "missing"}
