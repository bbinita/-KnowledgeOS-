import pytest

from apps.integrations.embeddings import EmbeddingError
from apps.integrations.llm import ChatResult, LLMError, LLMNotConfigured
from apps.rag.models import AnswerCitation, RagQuery

pytestmark = pytest.mark.django_db

CORPUS = """# Photosynthesis

Chlorophyll is the green pigment inside chloroplasts. It absorbs sunlight and
drives the light reactions that turn carbon dioxide and water into glucose.
"""


class StubChatProvider:
    def __init__(self, text: str, *, raises: Exception | None = None):
        self.text = text
        self.raises = raises
        self.calls: list[dict] = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        if self.raises:
            raise self.raises
        return ChatResult(
            text=self.text,
            model="stub-model",
            prompt_tokens=120,
            completion_tokens=20,
            total_tokens=140,
            latency_ms=7,
        )


@pytest.fixture
def corpus(document_factory, workspace, user):
    return document_factory(
        workspace=workspace,
        user=user,
        text=CORPUS,
        filename="photosynthesis.md",
    )


def _ask(client, workspace, question="What does chlorophyll do?", **extra):
    payload = {"question": question, **extra}
    return client.post(f"/api/v1/workspaces/{workspace.id}/ask/", payload, format="json")


def _stub(monkeypatch, text: str, *, raises: Exception | None = None):
    provider = StubChatProvider(text, raises=raises)
    monkeypatch.setattr("apps.rag.services.get_chat_provider", lambda: provider)
    return provider


def test_answer_with_valid_citation_is_persisted(auth_client, workspace, corpus, monkeypatch):
    provider = _stub(monkeypatch, "Chlorophyll absorbs sunlight [1].")

    response = _ask(auth_client, workspace)

    assert response.status_code == 200, response.data
    data = response.data
    assert data["status"] == RagQuery.Status.ANSWERED
    assert data["answer"] == "Chlorophyll absorbs sunlight [1]."
    assert data["citations"][0]["marker"] == 1
    assert data["citations"][0]["filename"] == "photosynthesis.md"
    assert data["citations"][0]["quote"]
    assert data["total_tokens"] == 140
    assert data["model"] == "stub-model"
    assert data["retrieval_latency_ms"] is not None
    assert data["generation_latency_ms"] is not None
    assert data["latency_ms"] is not None

    query = RagQuery.objects.get(pk=data["id"])
    assert query.citations.count() == 1
    assert query.metadata["retrieval"]
    assert query.metadata["retrieval_config"]["top_k"] == 4
    assert provider.calls[0]["system"].startswith("You are KnowledgeOS")
    assert "untrusted" in provider.calls[0]["user"]


def test_invented_citations_are_removed(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, "Chlorophyll absorbs sunlight [1][99].")

    response = _ask(auth_client, workspace)

    assert response.status_code == 200
    assert response.data["status"] == RagQuery.Status.ANSWERED
    assert "[99]" not in response.data["answer"]
    assert response.data["answer"] == "Chlorophyll absorbs sunlight [1]."
    assert [citation["marker"] for citation in response.data["citations"]] == [1]


def test_answer_with_only_invented_citations_is_not_surfaced(
    auth_client, workspace, corpus, monkeypatch
):
    _stub(monkeypatch, "Chlorophyll absorbs sunlight [99].")

    response = _ask(auth_client, workspace)

    assert response.status_code == 200
    assert response.data["status"] == RagQuery.Status.INSUFFICIENT_EVIDENCE
    assert response.data["citations"] == []
    assert "did not produce a supported citation" in response.data["answer"]


def test_model_can_declare_insufficient_evidence(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, "INSUFFICIENT_EVIDENCE")

    response = _ask(auth_client, workspace)

    assert response.status_code == 200
    assert response.data["status"] == RagQuery.Status.INSUFFICIENT_EVIDENCE
    assert response.data["citations"] == []
    query = RagQuery.objects.get(pk=response.data["id"])
    assert query.metadata["insufficient_reason"] == "model_insufficient_evidence"


def test_empty_workspace_returns_insufficient_evidence_without_calling_llm(
    auth_client, workspace, monkeypatch
):
    def explode():
        raise AssertionError("The LLM must not be called without ready documents.")

    monkeypatch.setattr("apps.rag.services.get_chat_provider", explode)

    response = _ask(auth_client, workspace)

    assert response.status_code == 200
    assert response.data["status"] == RagQuery.Status.INSUFFICIENT_EVIDENCE
    assert "no processed documents" in response.data["answer"]
    query = RagQuery.objects.get(pk=response.data["id"])
    assert query.metadata["insufficient_reason"] == "no_ready_documents"


def test_provider_failure_is_a_503_and_is_recorded(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, "", raises=LLMError("Provider exploded.", retryable=True))

    response = _ask(auth_client, workspace)

    assert response.status_code == 503
    assert response.data["error"]["code"] == "llm_unavailable"
    query = RagQuery.objects.get()
    assert query.status == RagQuery.Status.FAILED
    assert "Provider exploded" in query.error_message


def test_missing_key_is_a_503_with_a_specific_code(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, "", raises=LLMNotConfigured("Add OPENAI_API_KEY to .env."))

    response = _ask(auth_client, workspace)

    assert response.status_code == 503
    assert response.data["error"]["code"] == "llm_not_configured"
    assert "OPENAI_API_KEY" in response.data["error"]["message"]


def test_embedding_failure_is_a_503_with_a_specific_code(
    auth_client, workspace, corpus, monkeypatch
):
    def fail(*args, **kwargs):
        raise EmbeddingError("The local embedding model could not be loaded.")

    monkeypatch.setattr("apps.rag.services.retrieve", fail)

    response = _ask(auth_client, workspace)

    assert response.status_code == 503
    assert response.data["error"]["code"] == "embedding_unavailable"
    query = RagQuery.objects.get()
    assert query.status == RagQuery.Status.FAILED
    assert "embedding model" in query.error_message


def test_viewer_can_ask_but_non_member_cannot(
    workspace, user, other_user, auth_client, other_client, corpus, monkeypatch
):
    from apps.workspaces.models import WorkspaceMembership

    _stub(monkeypatch, "Chlorophyll absorbs sunlight [1].")
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )

    assert _ask(other_client, workspace).status_code == 200
    assert _ask(auth_client, workspace).status_code == 200


def test_non_member_gets_404(other_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, "Chlorophyll absorbs sunlight [1].")
    assert _ask(other_client, workspace).status_code == 404


def test_question_validation(auth_client, workspace):
    response = _ask(auth_client, workspace, question="hi")
    assert response.status_code == 400
    assert "question" in response.data["error"]["fields"]


def test_query_history_is_private_to_the_asking_user(
    auth_client, other_client, workspace, other_user, corpus, monkeypatch
):
    from apps.workspaces.models import WorkspaceMembership

    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    _stub(monkeypatch, "Chlorophyll absorbs sunlight [1].")
    assert _ask(auth_client, workspace).status_code == 200
    assert _ask(other_client, workspace).status_code == 200

    mine = auth_client.get(f"/api/v1/workspaces/{workspace.id}/queries/")
    theirs = other_client.get(f"/api/v1/workspaces/{workspace.id}/queries/")

    assert mine.data["count"] == 1
    assert theirs.data["count"] == 1
    assert mine.data["results"][0]["id"] != theirs.data["results"][0]["id"]


def test_citations_are_linked_to_real_chunks(auth_client, workspace, corpus, monkeypatch):
    _stub(monkeypatch, "Chlorophyll absorbs sunlight [1].")
    response = _ask(auth_client, workspace)

    citation = AnswerCitation.objects.get(query_id=response.data["id"])
    assert citation.chunk is not None
    assert citation.document_id is not None
    assert "Chlorophyll" in citation.chunk.content
    assert citation.quote == citation.chunk.content[:1200]
