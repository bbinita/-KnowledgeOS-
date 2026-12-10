from .models import Conversation


def conversations_for_user(user, workspace):
    """Only the creator sees a conversation, even inside a shared workspace."""
    return Conversation.objects.filter(workspace=workspace, created_by=user).order_by(
        "-last_activity_at"
    )


def get_conversation_for_user(user, workspace, conversation_id):
    return conversations_for_user(user, workspace).filter(pk=conversation_id).first()
