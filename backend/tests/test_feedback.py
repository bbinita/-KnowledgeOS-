import pytest

from apps.conversations.models import Conversation, Message
from apps.feedback.models import UserFeedback
from apps.rag.models import RagQuery

pytestmark = pytest.mark.django_db


def make_query(workspace, user, question="What does chlorophyll do?"):
    return RagQuery.objects.create(
        workspace=workspace,
        user=user,
        question=question,
        answer="It absorbs light [1].",
        status=RagQuery.Status.ANSWERED,
    )


def _feedback_url(workspace, query):
    return f"/api/v1/workspaces/{workspace.id}/queries/{query.id}/feedback/"


def test_query_feedback_is_upserted_and_returned_with_query(auth_client, workspace, user):
    query = make_query(workspace, user)

    first = auth_client.post(
        _feedback_url(workspace, query),
        {"rating": "not_helpful", "reason": "wrong_citation", "comment": "Cited the wrong page."},
        format="json",
    )
    assert first.status_code == 200, first.data
    feedback_id = first.data["id"]
    assert first.data["rating"] == "not_helpful"
    assert first.data["query_id"] == str(query.id)

    second = auth_client.post(
        _feedback_url(workspace, query),
        {"rating": "helpful", "reason": "wrong_citation"},
        format="json",
    )
    assert second.status_code == 200, second.data
    assert second.data["id"] == feedback_id
    assert second.data["rating"] == "helpful"
    # A reason describes a problem; it is cleared for an upvote.
    assert second.data["reason"] == ""
    assert UserFeedback.objects.count() == 1

    listed = auth_client.get(f"/api/v1/workspaces/{workspace.id}/queries/")
    assert listed.status_code == 200
    # A new vote replaces the previous one, including any comment it omitted.
    assert listed.data["results"][0]["my_feedback"] == {
        "rating": "helpful",
        "reason": "",
        "comment": "",
    }


def test_feedback_rejects_another_users_query(
    auth_client, other_client, workspace, user, other_user
):
    from apps.workspaces.services import create_workspace

    other_workspace = create_workspace(owner=other_user, name="Other")
    foreign_query = make_query(other_workspace, other_user)

    response = auth_client.post(
        _feedback_url(other_workspace, foreign_query),
        {"rating": "helpful"},
        format="json",
    )
    assert response.status_code == 404

    # Even inside a shared workspace, a colleague's query is private.
    shared_query = make_query(workspace, other_user)
    response = auth_client.post(
        _feedback_url(workspace, shared_query), {"rating": "helpful"}, format="json"
    )
    assert response.status_code == 404


def test_feedback_validates_rating_and_reason(auth_client, workspace, user):
    query = make_query(workspace, user)
    bad_rating = auth_client.post(
        _feedback_url(workspace, query), {"rating": "amazing"}, format="json"
    )
    assert bad_rating.status_code == 400
    assert "fields" in bad_rating.data["error"]

    bad_reason = auth_client.post(
        _feedback_url(workspace, query),
        {"rating": "not_helpful", "reason": "aliens"},
        format="json",
    )
    assert bad_reason.status_code == 400


def test_message_feedback_targets_only_own_assistant_messages(
    auth_client, other_client, workspace, user, other_user
):
    conversation = Conversation.objects.create(
        workspace=workspace, created_by=user, title="Photosynthesis"
    )
    assistant = Message.objects.create(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content="Chlorophyll absorbs light [1].",
        seq=2,
        status="answered",
    )
    user_message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content="What does chlorophyll do?",
        seq=1,
    )

    ok = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/messages/{assistant.id}/feedback/",
        {"rating": "helpful"},
        format="json",
    )
    assert ok.status_code == 200, ok.data

    wrong_role = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/messages/{user_message.id}/feedback/",
        {"rating": "helpful"},
        format="json",
    )
    assert wrong_role.status_code == 404

    not_owner = other_client.post(
        f"/api/v1/workspaces/{workspace.id}/messages/{assistant.id}/feedback/",
        {"rating": "helpful"},
        format="json",
    )
    assert not_owner.status_code in {403, 404}
