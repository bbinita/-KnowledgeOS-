from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.conversations.models import Message
from apps.rag.models import RagQuery

from .models import UserFeedback


def submit_query_feedback(
    *, workspace, user, query: RagQuery, rating: str, reason: str = "", comment: str = ""
) -> UserFeedback:
    if query.workspace_id != workspace.id or query.user_id != user.id:
        # Query history is private; another member's query is indistinguishable
        # from a missing one at the view layer, and this is defense in depth.
        raise PermissionDenied("You can only rate your own questions.")
    return _upsert(
        workspace=workspace,
        user=user,
        rag_query=query,
        message=None,
        rating=rating,
        reason=reason,
        comment=comment,
    )


def submit_message_feedback(
    *, workspace, user, message: Message, rating: str, reason: str = "", comment: str = ""
) -> UserFeedback:
    conversation = message.conversation
    if (
        conversation.workspace_id != workspace.id
        or conversation.created_by_id != user.id
        or message.role != Message.Role.ASSISTANT
    ):
        raise PermissionDenied("You can only rate assistant messages in your own chats.")
    return _upsert(
        workspace=workspace,
        user=user,
        rag_query=None,
        message=message,
        rating=rating,
        reason=reason,
        comment=comment,
    )


def _upsert(
    *,
    workspace,
    user,
    rag_query,
    message,
    rating: str,
    reason: str,
    comment: str,
) -> UserFeedback:
    if rating not in UserFeedback.Rating.values:
        raise ValidationError({"rating": ["Unknown rating."]})
    if reason and reason not in UserFeedback.Reason.values:
        raise ValidationError({"reason": ["Unknown feedback reason."]})

    defaults = {
        "workspace": workspace,
        "rating": rating,
        "reason": reason,
        "comment": (comment or "").strip()[:2000],
    }
    if rag_query is not None:
        feedback, _ = UserFeedback.objects.update_or_create(
            user=user, rag_query=rag_query, defaults=defaults
        )
    else:
        feedback, _ = UserFeedback.objects.update_or_create(
            user=user, message=message, defaults=defaults
        )
    return feedback
