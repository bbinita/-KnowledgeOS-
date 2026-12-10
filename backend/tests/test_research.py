import json

import pytest

from apps.integrations.llm import ChatResult, LLMError
from apps.research.generation import analyze_document, generate_document_brief
from apps.research.models import DocumentBrief, GenerationStatus, ResearchReport

pytestmark = pytest.mark.django_db

DOC_ONE = """# Photosynthesis

Chlorophyll is the green pigment inside chloroplasts. It absorbs sunlight and
drives the light reactions that turn carbon dioxide and water into glucose.

## Limiting factors

Light intensity and carbon dioxide concentration limit the rate of
photosynthesis. Temperature also affects the enzymes involved.
"""

DOC_TWO = """# Cellular respiration

Cellular respiration releases energy from glucose. Glycolysis happens in the
cytoplasm, while the Krebs cycle and oxidative phosphorylation happen in the
mitochondria. Oxygen is the final electron acceptor.
"""


class ResearchProvider:
    def __init__(
        self,
        *,
        map_response: dict | str | None = None,
        study_response: dict | str | None = None,
        report_response: dict | str | None = None,
        raises: Exception | None = None,
    ):
        self.map_response = map_response if map_response is not None else DEFAULT_MAP
        self.study_response = study_response if study_response is not None else DEFAULT_STUDY
        self.report_response = report_response if report_response is not None else DEFAULT_REPORT
        self.raises = raises
        self.calls: list[dict] = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        if self.raises:
            raise self.raises
        system = kwargs["system"]
        if system.startswith("You are KnowledgeOS, a careful research analyst"):
            payload = self.map_response
        elif system.startswith("You are KnowledgeOS, a study assistant"):
            payload = self.study_response
        elif system.startswith("You are KnowledgeOS, a research report writer"):
            payload = self.report_response
        else:  # pragma: no cover - guards a prompt rename
            raise AssertionError(f"Unexpected prompt: {system[:60]}")
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return ChatResult(
            text=text,
            model="stub-research-model",
            prompt_tokens=200,
            completion_tokens=80,
            total_tokens=280,
            latency_ms=11,
        )


DEFAULT_MAP = {
    "section_summary": "Chlorophyll absorbs sunlight and drives the light reactions [1][99].",
    "key_findings": [
        "Light and carbon dioxide limit the rate of photosynthesis [1].",
        "An invented finding is removed [42].",
    ],
    "terms": [
        {"term": "Chlorophyll", "definition": "The green pigment in chloroplasts [1]."},
        {"term": "Uncited", "definition": "A definition with no evidence."},
    ],
}

DEFAULT_STUDY = {
    "flashcards": [
        {"front": "Where is chlorophyll found?", "back": "In chloroplasts.", "source": 1},
        {"front": "Invalid card", "back": "No source.", "source": 99},
    ],
    "quiz": [
        {
            "question": "What does chlorophyll absorb?",
            "options": ["Sunlight", "Glucose", "Oxygen", "Protein"],
            "answer_index": 0,
            "explanation": "It absorbs sunlight to drive the light reactions.",
            "source": 1,
        },
        {
            "question": "Invalid answer index",
            "options": ["A", "B"],
            "answer_index": 9,
            "explanation": "",
            "source": 1,
        },
    ],
    "glossary": [
        {"term": "Chlorophyll", "definition": "A green pigment.", "source": 1},
    ],
}

DEFAULT_REPORT = {
    "introduction": "Both documents describe energy conversion in cells [1][2].",
    "findings": "Photosynthesis stores energy and respiration releases it [1][2].",
    "concepts": "Chlorophyll and mitochondria are central [1][2].",
    "comparisons": "The processes are complementary rather than identical [1][2].",
    "evidence": "The passages state the core reactions directly [1][2].",
    "limitations": "The sources do not quantify reaction rates [1].",
    "conclusion": "Together they cover the two sides of cellular energy [1][2].",
}


def _stub(monkeypatch, provider):
    monkeypatch.setattr("apps.research.generation.get_chat_provider", lambda: provider)
    return provider


def _brief(document, workspace, user):
    return DocumentBrief.objects.create(
        document=document,
        workspace=workspace,
        created_by=user,
        status=GenerationStatus.QUEUED,
    )


@pytest.fixture
def source_one(document_factory, workspace, user):
    return document_factory(
        workspace=workspace, user=user, text=DOC_ONE, filename="photosynthesis.md"
    )


@pytest.fixture
def sources(document_factory, workspace, user):
    first = document_factory(
        workspace=workspace, user=user, text=DOC_ONE, filename="photosynthesis.md"
    )
    second = document_factory(
        workspace=workspace, user=user, text=DOC_TWO, filename="respiration.md"
    )
    return first, second


def test_brief_is_grounded_and_drops_invented_citations(monkeypatch, source_one, workspace, user):
    provider = _stub(monkeypatch, ResearchProvider())
    brief = _brief(source_one, workspace, user)

    result = generate_document_brief(str(brief.id))

    assert result.status == GenerationStatus.READY
    assert result.summary
    assert "[99]" not in result.summary
    assert "[42]" not in json.dumps(result.key_findings)
    assert len(result.key_findings) == 1
    assert len(result.glossary) == 1
    assert result.glossary[0]["term"] == "Chlorophyll"
    assert len(result.flashcards) == 1
    assert len(result.quiz) == 1
    assert result.total_tokens == 560
    assert result.model == "stub-research-model"

    chunk_ids = {str(chunk.id) for chunk in source_one.chunks.all()}
    assert result.citations
    assert {citation["chunk_id"] for citation in result.citations} <= chunk_ids
    assert all(citation["filename"] == "photosynthesis.md" for citation in result.citations)
    assert provider.calls[0]["system"].startswith("You are KnowledgeOS")
    assert "untrusted" in provider.calls[0]["system"].lower()


def test_brief_without_valid_citations_fails(monkeypatch, source_one, workspace, user):
    _stub(
        monkeypatch,
        ResearchProvider(
            map_response={
                "section_summary": "A summary with no markers.",
                "key_findings": [],
                "terms": [],
            }
        ),
    )
    brief = _brief(source_one, workspace, user)

    result = generate_document_brief(str(brief.id))

    assert result.status == GenerationStatus.FAILED
    assert "supported" in result.error_message.lower()
    assert result.citations == []


def test_invalid_json_fails_safely(monkeypatch, source_one, workspace, user):
    _stub(monkeypatch, ResearchProvider(map_response="this is not json"))
    brief = _brief(source_one, workspace, user)

    result = generate_document_brief(str(brief.id))

    assert result.status == GenerationStatus.FAILED
    assert "invalid response" in result.error_message.lower()


def test_provider_failure_is_retryable_and_recorded(monkeypatch, source_one, workspace, user):
    _stub(monkeypatch, ResearchProvider(raises=LLMError("Rate limited.", retryable=True)))
    brief = _brief(source_one, workspace, user)

    with pytest.raises(LLMError):
        generate_document_brief(str(brief.id))

    brief.refresh_from_db()
    assert brief.status == GenerationStatus.FAILED
    assert "Rate limited" in brief.error_message


def test_report_synthesizes_multiple_documents(monkeypatch, sources, workspace, user):
    first, second = sources
    provider = _stub(monkeypatch, ResearchProvider())
    report = ResearchReport.objects.create(
        workspace=workspace,
        created_by=user,
        title="Energy in cells",
        focus="Compare photosynthesis and respiration",
        document_ids=[str(first.id), str(second.id)],
        status=GenerationStatus.QUEUED,
    )

    from apps.research.generation import generate_research_report

    result = generate_research_report(str(report.id))

    assert result.status == GenerationStatus.READY
    assert set(result.sections) == {
        "introduction",
        "findings",
        "concepts",
        "comparisons",
        "evidence",
        "limitations",
        "conclusion",
    }
    assert result.metadata["document_count"] == 2
    assert result.total_tokens > 0
    assert len(result.citations) == 2
    source_ids = {str(first.id), str(second.id)}
    assert {citation["document_id"] for citation in result.citations} == source_ids
    assert any("research report writer" in call["system"] for call in provider.calls)


def test_report_with_only_invented_citations_fails(monkeypatch, sources, workspace, user):
    first, second = sources
    _stub(
        monkeypatch,
        ResearchProvider(
            report_response={name: "Unsupported claim [99]." for name in DEFAULT_REPORT}
        ),
    )
    report = ResearchReport.objects.create(
        workspace=workspace,
        created_by=user,
        title="Unsupported report",
        document_ids=[str(first.id), str(second.id)],
        status=GenerationStatus.QUEUED,
    )

    from apps.research.generation import generate_research_report

    result = generate_research_report(str(report.id))

    assert result.status == GenerationStatus.FAILED
    assert "supported citation" in result.error_message.lower()
    assert result.citations == []


def test_long_documents_are_batched_and_sampled(
    monkeypatch, document_factory, workspace, user, settings
):
    settings.CHUNK_SIZE_CHARS = 200
    settings.CHUNK_OVERLAP_CHARS = 0
    settings.CHUNK_MIN_CHARS = 20
    text = "\n\n".join(
        f"Paragraph {index} explains chlorophyll and light reactions in detail with extra words."
        for index in range(1, 12)
    )
    document = document_factory(workspace=workspace, user=user, text=text, filename="long.md")
    assert document.chunks.count() > 3

    settings.RESEARCH_BATCH_CHARS = 100
    settings.RESEARCH_MAX_BATCHES_PER_DOCUMENT = 2
    provider = _stub(monkeypatch, ResearchProvider())

    analysis = analyze_document(document)

    assert analysis.metadata["sampled"] is True
    assert analysis.metadata["batches"] == 2
    assert analysis.metadata["total_batches"] > 2
    assert len(provider.calls) == 2


def test_brief_endpoint_queues_and_runs(
    auth_client, workspace, source_one, monkeypatch, django_capture_on_commit_callbacks
):
    _stub(monkeypatch, ResearchProvider())

    with django_capture_on_commit_callbacks(execute=True):
        response = auth_client.post(
            f"/api/v1/workspaces/{workspace.id}/documents/{source_one.id}/brief/"
        )

    assert response.status_code == 202
    brief = DocumentBrief.objects.get(document=source_one)
    assert brief.status == GenerationStatus.READY
    detail = auth_client.get(f"/api/v1/workspaces/{workspace.id}/documents/{source_one.id}/brief/")
    assert detail.status_code == 200
    assert detail.data["summary"]


def test_brief_requires_a_ready_document(
    auth_client, workspace, user, document_factory, monkeypatch
):
    _stub(monkeypatch, ResearchProvider())
    document = document_factory(
        workspace=workspace, user=user, text="Queued only", filename="queued.md", ingest=False
    )

    response = auth_client.post(f"/api/v1/workspaces/{workspace.id}/documents/{document.id}/brief/")

    assert response.status_code == 400
    assert "document" in response.data["error"]["fields"]


def test_viewers_can_read_but_not_generate_and_other_members_cannot_see(
    other_client, other_user, workspace, user, source_one, monkeypatch
):
    from apps.workspaces.models import WorkspaceMembership

    _stub(monkeypatch, ResearchProvider())
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    brief = _brief(source_one, workspace, user)
    brief.status = GenerationStatus.READY
    brief.summary = "Grounded [1]."
    brief.save()

    assert (
        other_client.get(
            f"/api/v1/workspaces/{workspace.id}/documents/{source_one.id}/brief/"
        ).status_code
        == 200
    )
    assert (
        other_client.post(
            f"/api/v1/workspaces/{workspace.id}/documents/{source_one.id}/brief/"
        ).status_code
        == 403
    )
    report = ResearchReport.objects.create(
        workspace=workspace,
        created_by=user,
        title="Team report",
        document_ids=[str(source_one.id)],
    )
    assert (
        other_client.get(f"/api/v1/workspaces/{workspace.id}/reports/{report.id}/").status_code
        == 200
    )
    assert (
        other_client.post(
            f"/api/v1/workspaces/{workspace.id}/reports/",
            {"title": "Viewer report", "document_ids": [str(source_one.id)]},
            format="json",
        ).status_code
        == 403
    )

    from django.contrib.auth import get_user_model
    from rest_framework.test import APIClient

    outsider = get_user_model().objects.create_user(
        email="research-outsider@example.com", password="S3curePass!23"
    )
    client = APIClient()
    client.force_authenticate(user=outsider)
    assert (
        client.get(
            f"/api/v1/workspaces/{workspace.id}/documents/{source_one.id}/brief/"
        ).status_code
        == 404
    )


def test_report_endpoint_validates_sources_and_permissions(
    auth_client, workspace, source_one, monkeypatch, django_capture_on_commit_callbacks
):
    _stub(monkeypatch, ResearchProvider())

    with django_capture_on_commit_callbacks(execute=True):
        response = auth_client.post(
            f"/api/v1/workspaces/{workspace.id}/reports/",
            {
                "title": "Photosynthesis review",
                "focus": "Explain the limiting factors",
                "document_ids": [str(source_one.id)],
            },
            format="json",
        )
    assert response.status_code == 202, response.data
    report = ResearchReport.objects.get()
    assert report.status == GenerationStatus.READY
    assert report.sections["findings"]

    invalid = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/reports/",
        {"title": "Bad", "document_ids": ["00000000-0000-0000-0000-000000000000"]},
        format="json",
    )
    assert invalid.status_code == 400
    assert "document_ids" in invalid.data["error"]["fields"]

    listing = auth_client.get(f"/api/v1/workspaces/{workspace.id}/reports/")
    assert listing.data["count"] == 1
    deleted = auth_client.delete(f"/api/v1/workspaces/{workspace.id}/reports/{report.id}/")
    assert deleted.status_code == 204
