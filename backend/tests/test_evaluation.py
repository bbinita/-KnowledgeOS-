import json

import pytest
from django.conf import settings

from apps.documents.models import Document
from apps.evaluation.dataset import DatasetError, validate_dataset
from apps.evaluation.judge import JudgeError, judge_answer
from apps.evaluation.models import EvaluationRun
from apps.evaluation.services import run_evaluation
from apps.integrations.llm import ChatResult

pytestmark = pytest.mark.django_db

CORPUS = """# Photosynthesis

Chlorophyll is the green pigment inside chloroplasts. It absorbs sunlight and
drives the light reactions that turn carbon dioxide and water into glucose.
"""

DATASET = {
    "name": "unit-dataset",
    "documents": [{"filename": "photosynthesis.md", "text": CORPUS}],
    "questions": [
        {
            "question": "What does chlorophyll do?",
            "answerable": True,
            "expected_document": "photosynthesis.md",
            "expected_phrases": ["chlorophyll", "absorbs sunlight"],
            "expected_answer": "Chlorophyll absorbs sunlight.",
        },
        {
            "question": "Who won the 1998 World Cup?",
            "answerable": False,
            "expected_answer": "",
        },
    ],
}


class StubProvider:
    def __init__(self, text: str):
        self.text = text
        self.calls = 0

    def complete(self, **kwargs):
        self.calls += 1
        return ChatResult(
            text=self.text,
            model="stub-model",
            prompt_tokens=40,
            completion_tokens=10,
            total_tokens=50,
            latency_ms=3,
        )


class GroundedAnswerProvider(StubProvider):
    """Answers the in-corpus question and declines the out-of-corpus one."""

    def complete(self, **kwargs):
        self.calls += 1
        text = "INSUFFICIENT_EVIDENCE" if "World Cup" in kwargs.get("user", "") else self.text
        return ChatResult(
            text=text,
            model="stub-model",
            prompt_tokens=40,
            completion_tokens=10,
            total_tokens=50,
            latency_ms=3,
        )


def test_dataset_validation_rejects_unknown_documents():
    with pytest.raises(DatasetError):
        validate_dataset(
            {
                "documents": [{"filename": "a.md", "text": "x"}],
                "questions": [
                    {
                        "question": "?",
                        "answerable": True,
                        "expected_document": "missing.md",
                    }
                ],
            }
        )


def test_judge_rejects_unparseable_output(monkeypatch):
    monkeypatch.setattr("apps.evaluation.judge.get_chat_provider", lambda: StubProvider("not json"))
    with pytest.raises(JudgeError):
        judge_answer(
            question="q",
            expected_answer="a",
            answer="a [1]",
            citations=[{"filename": "f", "quote": "a"}],
        )


def test_run_evaluation_stores_real_metrics_and_cleans_up(monkeypatch, user):
    answer_provider = GroundedAnswerProvider("Chlorophyll absorbs sunlight [1].")
    judge_provider = StubProvider(
        json.dumps(
            {
                "faithfulness": 0.9,
                "relevance": 1.0,
                "completeness": 0.8,
                "citation_support": 0.9,
                "unsupported_claims": [],
                "notes": "Supported by the passage.",
            }
        )
    )
    monkeypatch.setattr("apps.rag.services.get_chat_provider", lambda: answer_provider)
    monkeypatch.setattr("apps.evaluation.judge.get_chat_provider", lambda: judge_provider)

    run = run_evaluation(
        dataset=DATASET,
        config={
            "dataset": "unit",
            "top_k": 4,
            "chunk_size": settings.CHUNK_SIZE_CHARS,
            "overlap": settings.CHUNK_OVERLAP_CHARS,
            "min_chars": settings.CHUNK_MIN_CHARS,
            "respect_page_boundaries": True,
            "embedding_model": settings.EMBEDDING_MODEL,
            "chat_model": settings.OPENAI_CHAT_MODEL,
        },
        modes=["semantic", "hybrid"],
        retrieval_mode="hybrid",
        top_k=4,
        evaluate_answers=True,
        use_judge=True,
        sleep_seconds=0,
        actor=user,
    )

    assert run.status == EvaluationRun.Status.COMPLETED
    assert run.finished_at is not None
    assert set(run.retrieval_metrics) == {"semantic", "hybrid"}
    for data in run.retrieval_metrics.values():
        assert data["summary"]["questions"] == 1
        assert 0.0 <= data["summary"]["precision"] <= 1.0
        assert 0.0 <= data["summary"]["recall"] <= 1.0
        assert 0.0 <= data["summary"]["mrr"] <= 1.0

    answers = run.answer_metrics["summary"]
    assert answers["questions"] == 2
    assert answers["answered"] == 1
    assert answers["insufficient_accuracy"] == pytest.approx(1.0)
    assert answers["judged"] == 1
    assert answers["faithfulness"] == pytest.approx(0.9)
    assert answers["citation_precision"] == pytest.approx(1.0)

    # The seeded corpus is temporary; the measurements are not.
    assert not Document.objects.filter(original_filename="photosynthesis.md").exists()
    assert EvaluationRun.objects.filter(pk=run.id).exists()


def test_retrieval_command_reports_precision_and_recall(capsys):
    from django.core.management import call_command

    call_command("evaluate_retrieval", "--modes", "hybrid", "--top-k", "2")
    output = capsys.readouterr().out
    assert "precision@k" in output
    assert "recall@k" in output
    assert "hybrid" in output
