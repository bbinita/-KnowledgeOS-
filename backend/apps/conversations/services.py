import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import Conflict, ServiceUnavailable
from apps.integrations.llm import LLMError, get_chat_provider
from apps.rag.models import RagQuery
from apps.rag.services import answer_question

from .models import Conversation, Message
from .selectors import conversations_for_user

logger = logging.getLogger("apps.conversations")

NEW_CONVERSATION_TITLE = "New chat"

CONDENSE_SYSTEM_PROMPT = """You rewrite a follow-up question into a standalone search query.

Rules:
1. Use the conversation context only to resolve references (pronouns, "that one",
   "the second method", an earlier topic).
2. Do not answer the question and do not add facts.
3. Return only the rewritten question, with no quotes, labels or explanation.
4. Keep it under 300 characters."""

SUMMARY_SYSTEM_PROMPT = """You maintain a running summary of a research conversation.

Rules:
1. Preserve the user's goals, decisions, definitions and open questions.
2. Keep concrete names, numbers and document titles that later turns may refer to.
3. Do not invent facts and do not add opinions.
4. Write at most 250 words of plain text. No headings, no bullet symbols."""


def create_conversation(*, workspace, user, title: str | None = None) -> Conversation:
    return Conversation.objects.create(
        workspace=workspace,
        created_by=user,
        title=(title or "").strip()[:200] or NEW_CONVERSATION_TITLE,
    )


def rename_conversation(conversation: Conversation, title: str) -> Conversation:
    conversation.title = title.strip()[:200]
    conversation.save(update_fields=["title", "updated_at"])
    return conversation


def delete_conversation(conversation: Conversation) -> None:
    conversation.delete()


def list_conversations(*, workspace, user):
    return conversations_for_user(user, workspace)


def add_turn(
    *,
    conversation: Conversation,
    question: str,
    retrieval_mode: str = RagQuery.RetrievalMode.HYBRID,
    top_k: int | None = None,
    document_ids: list[str] | None = None,
) -> dict:
    """Append a user question and a grounded assistant answer.

    The conversation row is locked only while sequence numbers are assigned, not
    while the provider is running. A turn is rejected if the previous user
    message has no reply yet, which prevents two concurrent answers from
    interleaving in one thread.
    """
    context = build_context(conversation)
    retrieval_question = question
    rewritten = False
    if context["text"]:
        retrieval_question, rewritten = _condense_question(context["text"], question)

    user_message = _append_message(
        conversation=conversation,
        role=Message.Role.USER,
        content=question,
    )

    if conversation.title == NEW_CONVERSATION_TITLE and user_message.seq <= 2:
        title = _title_from_question(question)
        Conversation.objects.filter(pk=conversation.pk).update(title=title)
        conversation.title = title

    try:
        query = answer_question(
            workspace=conversation.workspace,
            user=conversation.created_by,
            question=question,
            retrieval_mode=retrieval_mode,
            top_k=top_k,
            document_ids=document_ids,
            retrieval_question=retrieval_question,
            conversation_context=context["text"] or None,
            context_metadata={
                "conversation_id": str(conversation.id),
                "context_message_count": context["message_count"],
                "has_summary": context["has_summary"],
                "context_rewritten": rewritten,
            },
        )
        assistant_message = _append_assistant(conversation, query, context)
    except ServiceUnavailable as exc:
        assistant_message = _append_failed(conversation, str(exc.detail), context)
        _schedule_summary(conversation)
        raise

    _schedule_summary(conversation)
    logger.info(
        "conversation.turn",
        extra={
            "conversation_id": str(conversation.id),
            "query_id": str(query.id),
            "status": query.status,
            "context_messages": context["message_count"],
            "rewritten": rewritten,
        },
    )
    return {
        "conversation": conversation,
        "user": user_message,
        "assistant": assistant_message,
        "context_message_count": context["message_count"],
        "has_summary": context["has_summary"],
        "rewritten": rewritten,
    }


def build_context(conversation: Conversation, *, before_seq: int | None = None) -> dict:
    """Build the bounded context sent with the next question.

    The summary covers everything up to `summary_seq`. The recent window then
    adds only messages after that point, newest first, until either the message
    count or the character budget is exhausted. This is the guarantee behind
    "follow-ups work without sending an unbounded transcript".
    """
    upto = before_seq if before_seq is not None else conversation.message_count + 1
    recent = list(
        Message.objects.filter(
            conversation=conversation,
            seq__gt=conversation.summary_seq,
            seq__lt=upto,
        ).order_by("-seq")[: settings.CONVERSATION_CONTEXT_MESSAGES]
    )
    recent.reverse()

    summary = (conversation.summary or "").strip()
    summary_budget = settings.CONVERSATION_CONTEXT_CHARS // 2
    if len(summary) > summary_budget:
        summary = summary[:summary_budget].rsplit(" ", 1)[0] + "…"

    blocks: list[str] = []
    remaining = settings.CONVERSATION_CONTEXT_CHARS - len(summary)
    for message in reversed(recent):
        block = _format_message(message)
        if len(block) > remaining:
            if blocks:
                break
            block = block[:remaining]
        blocks.append(block)
        remaining -= len(block)
        if remaining <= 0:
            break
    blocks.reverse()

    text = ""
    if summary:
        text += f"Summary of earlier conversation:\n{summary}\n\n"
    if blocks:
        text += "Recent turns:\n" + "\n".join(blocks)

    return {
        "text": text.strip(),
        "message_count": len(blocks),
        "has_summary": bool(summary),
        "summary_seq": conversation.summary_seq,
    }


def should_summarize(conversation: Conversation) -> bool:
    unsummarized = conversation.message_count - conversation.summary_seq
    threshold = settings.CONVERSATION_CONTEXT_MESSAGES + settings.CONVERSATION_SUMMARY_TRIGGER_EXTRA
    return unsummarized > threshold


def refresh_summary(conversation_id: str) -> dict:
    """Fold older messages into the rolling summary in bounded batches.

    Only messages outside the recent window are summarized. The function is
    best-effort: a provider failure is logged and the previous summary is kept,
    because losing a summary must not break the next question.
    """
    try:
        conversation = Conversation.objects.get(pk=conversation_id)
    except Conversation.DoesNotExist:
        return {"status": "missing"}

    target = conversation.message_count - settings.CONVERSATION_CONTEXT_MESSAGES
    if target <= conversation.summary_seq:
        return {"status": "noop", "summary_seq": conversation.summary_seq}

    provider = get_chat_provider()
    processed = 0
    tokens = 0
    while conversation.summary_seq < target:
        batch_end = min(
            target,
            conversation.summary_seq + settings.CONVERSATION_SUMMARY_BATCH_MESSAGES,
        )
        messages = list(
            Message.objects.filter(
                conversation=conversation,
                seq__gt=conversation.summary_seq,
                seq__lte=batch_end,
            ).order_by("seq")
        )
        if not messages:
            break

        transcript = "\n".join(_format_message(message) for message in messages)
        if len(transcript) > settings.CONVERSATION_SUMMARY_MAX_CHARS:
            transcript = transcript[: settings.CONVERSATION_SUMMARY_MAX_CHARS]

        user_prompt = (
            f"Existing summary:\n{conversation.summary or '(none)'}\n\n"
            f"New transcript to fold in:\n{transcript}\n\n"
            "Return the updated summary."
        )
        try:
            completion = provider.complete(
                system=SUMMARY_SYSTEM_PROMPT,
                user=user_prompt,
                temperature=0.1,
                max_tokens=500,
            )
        except LLMError as exc:
            logger.warning(
                "conversation.summary.failed",
                extra={"conversation_id": str(conversation.id), "error": exc.message},
            )
            return {
                "status": "failed",
                "summary_seq": conversation.summary_seq,
                "processed": processed,
            }

        conversation.summary = completion.text.strip()
        conversation.summary_seq = batch_end
        tokens += completion.total_tokens or 0
        metadata = conversation.metadata or {}
        metadata["summary_tokens"] = int(metadata.get("summary_tokens", 0)) + (
            completion.total_tokens or 0
        )
        metadata["summary_updated_at"] = timezone.now().isoformat()
        conversation.metadata = metadata
        conversation.save(update_fields=["summary", "summary_seq", "metadata", "updated_at"])
        processed += len(messages)
        logger.info(
            "conversation.summary.updated",
            extra={
                "conversation_id": str(conversation.id),
                "summary_seq": conversation.summary_seq,
                "messages": len(messages),
            },
        )

    return {
        "status": "ready",
        "summary_seq": conversation.summary_seq,
        "processed": processed,
        "tokens": tokens,
    }


def _append_message(
    *,
    conversation: Conversation,
    role: str,
    content: str,
    status: str = "",
    error_message: str = "",
    rag_query: RagQuery | None = None,
    metadata: dict | None = None,
) -> Message:
    with transaction.atomic():
        locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
        last = Message.objects.filter(conversation=locked).order_by("-seq").first()
        if role == Message.Role.USER and last is not None and last.role == Message.Role.USER:
            raise Conflict(
                "The previous question is still being answered. Wait for the reply "
                "before sending another message."
            )
        seq = locked.message_count + 1
        message = Message.objects.create(
            conversation=locked,
            role=role,
            content=content,
            seq=seq,
            status=status,
            error_message=error_message,
            rag_query=rag_query,
            metadata=metadata or {},
        )
        locked.message_count = seq
        locked.save(update_fields=["message_count", "last_activity_at"])
    conversation.message_count = seq
    return message


def _append_assistant(conversation: Conversation, query: RagQuery, context: dict) -> Message:
    content = query.answer or (
        query.error_message if query.status == RagQuery.Status.FAILED else ""
    )
    return _append_message(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=content,
        status=query.status,
        error_message=query.error_message,
        rag_query=query,
        metadata={
            "context_message_count": context["message_count"],
            "has_summary": context["has_summary"],
        },
    )


def _append_failed(conversation: Conversation, message: str, context: dict) -> Message:
    return _append_message(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=message,
        status=Message.Status.FAILED,
        error_message=message,
        metadata={
            "context_message_count": context["message_count"],
            "has_summary": context["has_summary"],
        },
    )


def _condense_question(context_text: str, question: str) -> tuple[str, bool]:
    """Rewrite a follow-up into a standalone query; fall back safely.

    A rewrite failure must not block the answer. The original question is still
    grounded against retrieved passages, so the worst case is weaker retrieval,
    never a fabricated source.
    """
    try:
        completion = get_chat_provider().complete(
            system=CONDENSE_SYSTEM_PROMPT,
            user=f"Conversation context:\n{context_text}\n\nLatest question: {question}",
            temperature=0.0,
            max_tokens=120,
        )
    except LLMError as exc:
        logger.info("conversation.rewrite.failed", extra={"error": exc.message})
        return question, False

    candidate = completion.text.strip().strip('"').strip()
    candidate = " ".join(candidate.split())
    if not candidate or len(candidate) < 3 or len(candidate) > 500:
        return question, False
    return candidate, True


def _schedule_summary(conversation: Conversation) -> None:
    if not should_summarize(conversation):
        return
    from .tasks import refresh_conversation_summary

    transaction.on_commit(lambda: refresh_conversation_summary.delay(str(conversation.id)))


def _format_message(message: Message) -> str:
    label = "User" if message.role == Message.Role.USER else "Assistant"
    content = " ".join((message.content or "").split())
    if len(content) > settings.CONVERSATION_MESSAGE_CHARS:
        content = content[: settings.CONVERSATION_MESSAGE_CHARS].rsplit(" ", 1)[0] + "…"
    return f"{label}: {content}"


def _title_from_question(question: str) -> str:
    cleaned = " ".join(question.split())
    if len(cleaned) <= 80:
        return cleaned
    return cleaned[:77].rsplit(" ", 1)[0] + "…"
