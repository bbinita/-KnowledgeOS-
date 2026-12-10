import pytest

from apps.documents.models import DocumentChunk
from apps.integrations.embeddings import get_embedding_provider
from apps.retrieval.services import (
    hybrid_search,
    keyword_search,
    retrieve,
    semantic_search,
)

pytestmark = pytest.mark.django_db

PHOTOSYNTHESIS = """# Photosynthesis

Chlorophyll is the green pigment inside chloroplasts. It absorbs sunlight and
starts the light reactions that convert carbon dioxide and water into glucose.
"""

VECTOR_INDEX = """# Vector indexes

An HNSW index stores embeddings in a navigable graph and supports approximate
nearest-neighbour search. Cosine distance is used when vectors are normalized.
"""


@pytest.fixture
def corpus(document_factory, workspace, user):
    return {
        "photosynthesis": document_factory(
            workspace=workspace,
            user=user,
            text=PHOTOSYNTHESIS,
            filename="photosynthesis.md",
        ),
        "vectors": document_factory(
            workspace=workspace,
            user=user,
            text=VECTOR_INDEX,
            filename="vectors.md",
        ),
    }


def test_semantic_search_returns_the_relevant_passage(workspace, corpus):
    results = semantic_search(
        workspace=workspace,
        question="chlorophyll absorbs sunlight",
        top_k=2,
        min_similarity=0.0,
    )

    assert results
    assert results[0].chunk.document.original_filename == "photosynthesis.md"
    assert results[0].similarity is not None
    assert results[0].similarity > 0


def test_keyword_search_matches_exact_terms(workspace, corpus):
    results = keyword_search(workspace=workspace, question="HNSW", top_k=5)

    assert results
    assert all("HNSW" in item.chunk.content for item in results)
    assert results[0].keyword_rank == 1


def test_keyword_search_does_not_require_every_question_word(workspace, corpus):
    # "plants" and "inside" do not both appear in the passage; an AND query
    # would return nothing, which is the failure mode this guards against.
    results = keyword_search(
        workspace=workspace,
        question="How does chlorophyll absorb sunlight in plants?",
        top_k=5,
    )

    assert results
    assert results[0].chunk.document.original_filename == "photosynthesis.md"


def test_hybrid_search_uses_both_retrievers(workspace, corpus):
    results = hybrid_search(
        workspace=workspace,
        question="How does HNSW use cosine distance?",
        top_k=4,
        min_similarity=0.0,
    )

    assert results
    top = results[0]
    assert top.vector_rank is not None
    assert top.keyword_rank is not None
    assert top.score > 0


def test_workspace_isolation(document_factory, workspace, corpus, other_workspace, other_user):
    document_factory(
        workspace=other_workspace,
        user=other_user,
        text="# Secret\n\nQuantum quasar materialization is private to another workspace.",
        filename="secret.md",
    )

    results = semantic_search(
        workspace=workspace,
        question="quantum quasar materialization",
        top_k=10,
        min_similarity=0.0,
    )

    assert all(item.chunk.workspace_id == workspace.id for item in results)
    assert all(item.chunk.document.original_filename != "secret.md" for item in results)


def test_document_filter_limits_results(workspace, corpus):
    results = retrieve(
        workspace=workspace,
        question="embeddings and chlorophyll",
        mode="semantic",
        top_k=10,
        min_similarity=0.0,
        document_ids=[str(corpus["vectors"].id)],
    )

    assert results
    assert {str(item.chunk.document_id) for item in results} == {str(corpus["vectors"].id)}


def test_similarity_threshold_can_exclude_everything(workspace, corpus):
    results = semantic_search(
        workspace=workspace,
        question="unrelated municipal tax policy",
        top_k=5,
        min_similarity=0.99,
    )

    assert results == []


def test_chunks_of_unready_documents_are_not_retrievable(document_factory, workspace, user):
    document = document_factory(
        workspace=workspace,
        user=user,
        text="# Draft\n\nThis document is still uploading and must not be searchable.",
        filename="draft.md",
        ingest=False,
    )
    vector = get_embedding_provider().embed_documents(["still uploading searchable"])[0]
    DocumentChunk.objects.create(
        document=document,
        workspace=workspace,
        chunk_index=0,
        content="This document is still uploading and must not be searchable.",
        token_count=10,
        char_start=0,
        char_end=68,
        embedding=vector,
        embedding_model="deterministic-test-embedder",
    )

    results = semantic_search(
        workspace=workspace,
        question="still uploading searchable",
        top_k=10,
        min_similarity=0.0,
    )

    assert results == []


def test_keyword_mode_via_retrieve(workspace, corpus):
    results = retrieve(
        workspace=workspace,
        question="chloroplasts",
        mode="keyword",
        top_k=3,
    )

    assert results
    assert results[0].chunk.document.original_filename == "photosynthesis.md"
