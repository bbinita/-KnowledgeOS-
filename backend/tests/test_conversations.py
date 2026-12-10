import pytest

from apps.conversations.models import Conversation, Message
from apps.conversations.services import build_context, create_conversation, refresh_summary
from apps.integrations.llm import ChatResult, LLMError
from apps.rag.models import RagQuery

pytestmark = pytest.mark.django_db

CORPUS = """# Photosynthesis

Chlorophyll is the green pigment inside chloroplasts. It absorbs sunlight and
drives the light reactions that turn carbon dioxide and water into glucose.
"""


class RoutingProvider:
    """Answers each prompt type with a deterministic fixture."""

    def __init__(
        self,
        *,
        answer: str = "Chlorophyll absorbs sunlight [1].",
        rewrite: str = "What does chlorophyll do with sunlight?",
        summary: str = "The user asked about chlorophyll and photosynthesis.",
        raise_answer: Exception | None = None,
    ):
        self.answer = answer
        self.rewrite = rewrite
        self.summary = summary
        self.raise_answer = raise_answer
        self.calls: list[dict] = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        system = kwargs["system"]
        if system.startswith("You rewrite"):
            text = self.rewrite
        elif system.startswith("You maintain"):
            text = self.summary
        else:
            if self.raise_answer:
                raise self.raise_answer
            text = self.answer
        return ChatResult(
            text=text,
            model="stub-model",
            prompt_tokens=50,
            completion_tokens=10,
            total_tokens=60,
            latency_ms=5,
        )


def _stub(monkeypatch, provider):
    monkeypatch.setattr("apps.conversations.services.get_chat_provider", lambda: provider)
    monkeypatch.setattr("apps.rag.services.get_chat_provider", lambda: provider)
    return provider


@pytest.fixture
def corpus(document_factory, workspace, user):
    return document_factory(
        workspace=workspace, user=user, text=CORPUS, filename="photosynthesis.md"
    )


def _create(client, workspace, title=None):
    payload = {"title": title} if title else {}
    return client.post(f"/api/v1/workspaces/{workspace.id}/conversations/", payload, format="json")


def _send(client, workspace, conversation, question, **extra):
    return client.post(
        f"/api/v1/workspaces/{workspace.id}/conversations/{conversation.id}/messages/",
        {"question": question, **extra},
        format="json",
    )


def test_conversation_crud_and_title_from_first_question(
    auth_client, workspace, corpus, monkeypatch
):
    _stub(monkeypatch, RoutingProvider())
    response = _create(auth_client, workspace)
    assert response.status_code == 201
    conversation_id = response.data["id"]
    assert response.data["title"] == "New chat"

    turn = _send(
        auth_client,
        workspace,
        Conversation.objects.get(pk=conversation_id),
        "What does chlorophyll do?",
    )
    assert turn.status_code == 201, turn.data
    assert turn.data["user"]["role"] == "user"
    assert turn.data["assistant"]["role"] == "assistant"
    assert turn.data["assistant"]["citations"][0]["filename"] == "photosynthesis.md"
    assert turn.data["conversation"]["title"].startswith("What does chlorophyll")

    renamed = auth_client.patch(
        f"/api/v1/workspaces/{workspace.id}/conversations/{conversation_id}/",
        {"title": "Photosynthesis deep dive"},
        format="json",
    )
    assert renamed.status_code == 200
    assert renamed.data["title"] == "Photosynthesis deep dive"

    listing = auth_client.get(f"/api/v1/workspaces/{workspace.id}/conversations/")
    assert listing.data["count"] == 1

    deleted = auth_client.delete(
        f"/api/v1/workspaces/{workspace.id}/conversations/{conversation_id}/"
    )
    assert deleted.status_code == 204
    assert not Conversation.objects.exists()


def test_follow_up_uses_rewritten_query_and_bounded_context(
    auth_client, workspace, corpus, monkeypatch
):
    provider = _stub(monkeypatch, RoutingProvider())
    conversation = create_conversation(workspace=workspace, user=workspace.owner)

    first = _send(auth_client, workspace, conversation, "What does chlorophyll do?")
    assert first.status_code == 201
    second = _send(auth_client, workspace, conversation, "And what about sunlight?")
    assert second.status_code == 201

    last_query = RagQuery.objects.order_by("-created_at").first()
    assert last_query.question == "And what about sunlight?"
    assert last_query.metadata["retrieval_question"] == "What does chlorophyll do with sunlight?"
    assert last_query.metadata["context_message_count"] == 2
    assert last_query.metadata["conversation_id"] == str(conversation.id)

    answer_call = provider.calls[-1]
    assert "<conversation>" in answer_call["user"]
    assert "not evidence" in answer_call["user"]


def test_context_window_is_bounded_even_with_a_long_thread(workspace, user, settings):
    conversation = create_conversation(workspace=workspace, user=user)
    conversation.summary = "Earlier summary."
    conversation.summary_seq = 10
    conversation.message_count = 40
    conversation.save()
    for seq in range(11, 41):
        Message.objects.create(
            conversation=conversation,
            role=Message.Role.USER if seq % 2 else Message.Role.ASSISTANT,
            content=f"Message {seq} " + ("detail " * 200),
            seq=seq,
        )

    context = build_context(conversation)

    assert context["has_summary"] is True
    assert context["message_count"] <= settings.CONVERSATION_CONTEXT_MESSAGES
    assert len(context["text"]) <= settings.CONVERSATION_CONTEXT_CHARS + 200
    assert "Earlier summary." in context["text"]
    assert "Message 1 " not in context["text"]


def test_rolling_summary_processes_bounded_batches(workspace, user, settings, monkeypatch):
    provider = _stub(monkeypatch, RoutingProvider(summary="Updated running summary."))
    conversation = create_conversation(workspace=workspace, user=user)
    conversation.message_count = 30
    conversation.save()
    for seq in range(1, 31):
        Message.objects.create(
            conversation=conversation,
            role=Message.Role.USER if seq % 2 else Message.Role.ASSISTANT,
            content=f"Turn {seq}",
            seq=seq,
        )

    result = refresh_summary(str(conversation.id))

    conversation.refresh_from_db()
    expected_target = 30 - settings.CONVERSATION_CONTEXT_MESSAGES
    assert result["status"] == "ready"
    assert conversation.summary_seq == expected_target
    assert conversation.summary == "Updated running summary."
    assert 1 <= len(provider.calls) <= 3
    for call in provider.calls:
        assert len(call["user"]) <= settings.CONVERSATION_SUMMARY_MAX_CHARS + 300


def test_failed_turn_is_kept_in_the_thread(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, RoutingProvider(raise_answer=LLMError("Provider down.", retryable=True)))
    conversation = create_conversation(workspace=workspace, user=workspace.owner)

    response = _send(auth_client, workspace, conversation, "What does chlorophyll do?")

    assert response.status_code == 503
    assert response.data["error"]["code"] == "llm_unavailable"
    messages = list(conversation.messages.order_by("seq"))
    assert [message.role for message in messages] == ["user", "assistant"]
    assert messages[-1].status == Message.Status.FAILED
    assert "Provider down" in messages[-1].error_message


def test_a_pending_question_blocks_a_second_send(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, RoutingProvider())
    conversation = create_conversation(workspace=workspace, user=workspace.owner)
    Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content="First question?",
        seq=1,
    )
    conversation.message_count = 1
    conversation.save()

    response = _send(auth_client, workspace, conversation, "Second question?")

    assert response.status_code == 409
    assert conversation.messages.count() == 1


def test_conversations_are_private_and_workspace_scoped(
    auth_client, other_client, workspace, other_user, corpus, monkeypatch
):
    from apps.workspaces.models import WorkspaceMembership

    _stub(monkeypatch, RoutingProvider())
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    conversation = create_conversation(workspace=workspace, user=workspace.owner)

    theirs = other_client.get(f"/api/v1/workspaces/{workspace.id}/conversations/")
    assert theirs.data["count"] == 0
    detail = other_client.get(f"/api/v1/workspaces/{workspace.id}/conversations/{conversation.id}/")
    assert detail.status_code == 404
    assert (
        other_client.get(
            f"/api/v1/workspaces/{workspace.id}/conversations/{conversation.id}/messages/"
        ).status_code
        == 404
    )


def test_viewer_can_chat_but_a_non_member_cannot(
    other_client, workspace, other_user, corpus, monkeypatch
):
    from django.contrib.auth import get_user_model

    from apps.workspaces.models import WorkspaceMembership

    _stub(monkeypatch, RoutingProvider())
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    created = _create(other_client, workspace)
    assert created.status_code == 201
    response = _send(
        other_client,
        workspace,
        Conversation.objects.get(pk=created.data["id"]),
        "What is chlorophyll?",
    )
    assert response.status_code == 201

    outsider = get_user_model().objects.create_user(
        email="outsider@example.com", password="S3curePass!23"
    )
    from rest_framework.test import APIClient

    client = APIClient()
    client.force_authenticate(user=outsider)
    assert _create(client, workspace).status_code == 404


def test_message_validation_and_last_activity(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, RoutingProvider())
    conversation = create_conversation(workspace=workspace, user=workspace.owner)
    before = conversation.last_activity_at
    assert _send(auth_client, workspace, conversation, "hi").status_code == 400
    turn = _send(auth_client, workspace, conversation, "What does chlorophyll do?")
    assert turn.status_code == 201
    conversation.refresh_from_db()
    assert conversation.last_activity_at >= before
    assert conversation.message_count == 2
    assert [message.seq for message in conversation.messages.order_by("seq")] == [1, 2]
