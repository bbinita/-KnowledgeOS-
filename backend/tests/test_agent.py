import json

import pytest

from apps.agent.models import AgentRun
from apps.agent.services import execute_agent_run
from apps.integrations.llm import ChatResult
from apps.workspaces.models import WorkspaceMembership

pytestmark = pytest.mark.django_db

CORPUS = """# Photosynthesis

Chlorophyll is the green pigment inside chloroplasts. It absorbs sunlight and
drives the light reactions that turn carbon dioxide and water into glucose.
"""


class ScriptedProvider:
    def __init__(self, responses: list[str]):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        text = self.responses.pop(0) if self.responses else "INSUFFICIENT_EVIDENCE"
        return ChatResult(
            text=text,
            model="stub-agent-model",
            prompt_tokens=60,
            completion_tokens=20,
            total_tokens=80,
            latency_ms=5,
        )


@pytest.fixture
def corpus(document_factory, workspace, user):
    return document_factory(
        workspace=workspace, user=user, text=CORPUS, filename="photosynthesis.md"
    )


def _run(workspace, user, question="What does chlorophyll do?"):
    return AgentRun.objects.create(
        workspace=workspace, created_by=user, question=question, max_queries=4
    )


def _patch(monkeypatch, responses):
    provider = ScriptedProvider(responses)
    monkeypatch.setattr("apps.agent.services.get_chat_provider", lambda: provider)
    return provider


def test_agent_plans_searches_and_returns_cited_answer(monkeypatch, workspace, user, corpus):
    provider = _patch(
        monkeypatch,
        [
            json.dumps({"queries": ["chlorophyll function", "light reactions"]}),
            "Chlorophyll absorbs sunlight and drives the light reactions [1].",
        ],
    )
    run = _run(workspace, user)

    result = execute_agent_run(str(run.id))

    assert result.status == AgentRun.Status.READY
    assert result.answer == "Chlorophyll absorbs sunlight and drives the light reactions [1]."
    assert result.plan["source"] == "model"
    assert result.queries == ["chlorophyll function", "light reactions"]
    assert len(result.evidence) >= 1
    assert result.citations[0]["marker"] == 1
    assert result.citations[0]["filename"] == "photosynthesis.md"
    assert result.total_tokens == 160
    assert result.latency_ms is not None
    assert len(provider.calls) == 2
    assert provider.calls[1]["system"].startswith("You are KnowledgeOS")


def test_agent_drops_invented_citations(monkeypatch, workspace, user, corpus):
    _patch(
        monkeypatch,
        [
            json.dumps({"queries": ["chlorophyll"]}),
            "Chlorophyll absorbs sunlight [1][99].",
        ],
    )
    result = execute_agent_run(str(_run(workspace, user).id))

    assert result.status == AgentRun.Status.READY
    assert result.answer == "Chlorophyll absorbs sunlight [1]."
    assert [citation["marker"] for citation in result.citations] == [1]


def test_agent_with_only_invented_citations_reports_insufficient(
    monkeypatch, workspace, user, corpus
):
    _patch(
        monkeypatch,
        [json.dumps({"queries": ["chlorophyll"]}), "Chlorophyll absorbs sunlight [99]."],
    )
    result = execute_agent_run(str(_run(workspace, user).id))

    assert result.status == AgentRun.Status.INSUFFICIENT_EVIDENCE
    assert result.error_message == "no_valid_citations"
    assert result.citations == []


def test_malformed_plan_falls_back_to_the_question(monkeypatch, workspace, user, corpus):
    provider = _patch(
        monkeypatch,
        ["not json at all", "Chlorophyll absorbs sunlight [1]."],
    )
    question = "What does chlorophyll do?"
    result = execute_agent_run(str(_run(workspace, user, question=question).id))

    assert result.status == AgentRun.Status.READY
    assert result.plan["source"] == "fallback"
    assert result.queries == [question]
    assert len(provider.calls) == 2


def test_agent_does_not_search_when_workspace_has_no_documents(monkeypatch, workspace, user):
    provider = _patch(monkeypatch, [])
    result = execute_agent_run(str(_run(workspace, user).id))

    assert result.status == AgentRun.Status.INSUFFICIENT_EVIDENCE
    assert result.error_message == "no_ready_documents"
    assert provider.calls == []


def test_agent_endpoint_requires_editor_and_caps_queries(
    auth_client, workspace, user, corpus, other_user
):
    WorkspaceMembership.objects.create(
        workspace=workspace, user=other_user, role=WorkspaceMembership.Role.VIEWER
    )
    from rest_framework.test import APIClient

    viewer_client = APIClient()
    viewer_client.force_authenticate(user=other_user)
    denied = viewer_client.post(
        f"/api/v1/workspaces/{workspace.id}/agent/run/",
        {"question": "What does chlorophyll do?"},
        format="json",
    )
    assert denied.status_code == 403

    response = auth_client.post(
        f"/api/v1/workspaces/{workspace.id}/agent/run/",
        {"question": "What does chlorophyll do?", "max_queries": 8},
        format="json",
    )
    assert response.status_code == 202, response.data
    assert response.data["status"] == "queued"
    assert response.data["max_queries"] == 4

    listed = auth_client.get(f"/api/v1/workspaces/{workspace.id}/agent/")
    assert listed.status_code == 200
    assert listed.data["count"] == 1
