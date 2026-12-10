import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import QuerySet
from pgvector.django import CosineDistance

from apps.documents.models import Document, DocumentChunk
from apps.integrations.embeddings import get_embedding_provider

logger = logging.getLogger("apps.retrieval")


@dataclass
class RetrievedChunk:
    chunk: DocumentChunk
    score: float
    similarity: float | None = None
    vector_rank: int | None = None
    keyword_rank: int | None = None
    keyword_score: float | None = None


def _base_queryset(workspace, document_ids: Sequence[str] | None = None) -> QuerySet[DocumentChunk]:
    """Only ready documents can be retrieved.

    Filtering on `document__status` (not just `embedding is not null`) keeps a
    document that is being re-ingested out of results until its new chunks and
    vectors are committed.
    """
    queryset = DocumentChunk.objects.filter(
        workspace=workspace,
        document__status=Document.Status.READY,
    ).select_related("document")
    if document_ids:
        queryset = queryset.filter(document_id__in=list(document_ids))
    return queryset


def semantic_search(
    *,
    workspace,
    question: str,
    top_k: int = 6,
    min_similarity: float = 0.25,
    document_ids: Sequence[str] | None = None,
    candidate_k: int | None = None,
) -> list[RetrievedChunk]:
    """Cosine nearest neighbours over the workspace's chunks."""
    vector = get_embedding_provider().embed_query(question)
    limit = candidate_k or max(top_k * 4, 20)
    queryset = (
        _base_queryset(workspace, document_ids)
        .exclude(embedding=None)
        .annotate(distance=CosineDistance("embedding", vector))
        .filter(distance__lte=1.0 - min_similarity)
        # Keep the database ordering to the distance alone so the HNSW index is
        # used. Tie-breaking happens in Python, where it cannot defeat the index.
        .order_by("distance")[:limit]
    )

    results: list[RetrievedChunk] = []
    ordered = sorted(
        queryset,
        key=lambda chunk: (chunk.distance, chunk.document.original_filename, chunk.chunk_index),
    )
    for rank, chunk in enumerate(ordered, start=1):
        similarity = max(-1.0, min(1.0, 1.0 - float(chunk.distance)))
        results.append(
            RetrievedChunk(
                chunk=chunk,
                score=similarity,
                similarity=similarity,
                vector_rank=rank,
            )
        )
    return results


def keyword_search(
    *,
    workspace,
    question: str,
    top_k: int = 6,
    document_ids: Sequence[str] | None = None,
    candidate_k: int | None = None,
) -> list[RetrievedChunk]:
    """PostgreSQL full-text search over the generated `content_tsv` column.

    Question words are OR-ed (`|`) rather than AND-ed. An AND query requires
    every non-stopword to appear, which makes natural-language questions fail
    on a single missing word. Ranking still rewards chunks that match more
    terms, and fusion only consumes the resulting order.
    """
    terms = re.findall(r"[A-Za-z0-9_]{2,}", question)
    if not terms:
        return []
    search_query = SearchQuery(" | ".join(terms), config="english", search_type="raw")
    limit = candidate_k or max(top_k * 4, 20)
    queryset = (
        _base_queryset(workspace, document_ids)
        .annotate(search_rank=SearchRank("content_tsv", search_query))
        .filter(content_tsv=search_query)
        .order_by("-search_rank", "document__original_filename", "chunk_index")[:limit]
    )

    results: list[RetrievedChunk] = []
    for rank, chunk in enumerate(queryset, start=1):
        results.append(
            RetrievedChunk(
                chunk=chunk,
                score=float(chunk.search_rank),
                keyword_rank=rank,
                keyword_score=float(chunk.search_rank),
            )
        )
    return results


def hybrid_search(
    *,
    workspace,
    question: str,
    top_k: int = 6,
    min_similarity: float = 0.25,
    document_ids: Sequence[str] | None = None,
    rrf_k: int | None = None,
    candidate_k: int | None = None,
) -> list[RetrievedChunk]:
    """Fuse semantic and lexical rankings with reciprocal rank fusion.

    RRF is used instead of adding raw scores because cosine similarity and
    `ts_rank` live on different scales. RRF only needs ranks, which makes the
    combination stable when either retriever changes.
    """
    rrf_k = rrf_k or settings.RAG_RRF_K
    candidate_k = candidate_k or max(top_k * 5, settings.RAG_CANDIDATE_K)

    vector_results = semantic_search(
        workspace=workspace,
        question=question,
        top_k=top_k,
        min_similarity=min_similarity,
        document_ids=document_ids,
        candidate_k=candidate_k,
    )
    keyword_results = keyword_search(
        workspace=workspace,
        question=question,
        top_k=top_k,
        document_ids=document_ids,
        candidate_k=candidate_k,
    )

    fused: dict[str, RetrievedChunk] = {}
    for results in (vector_results, keyword_results):
        for item in results:
            existing = fused.get(str(item.chunk.pk))
            if existing is None:
                fused[str(item.chunk.pk)] = RetrievedChunk(
                    chunk=item.chunk,
                    score=0.0,
                    similarity=item.similarity,
                    vector_rank=item.vector_rank,
                    keyword_rank=item.keyword_rank,
                    keyword_score=item.keyword_score,
                )
            else:
                existing.similarity = existing.similarity or item.similarity
                existing.vector_rank = existing.vector_rank or item.vector_rank
                existing.keyword_rank = existing.keyword_rank or item.keyword_rank
                existing.keyword_score = existing.keyword_score or item.keyword_score

    for item in vector_results:
        if item.vector_rank:
            fused[str(item.chunk.pk)].score += 1.0 / (rrf_k + item.vector_rank)
    for item in keyword_results:
        if item.keyword_rank:
            fused[str(item.chunk.pk)].score += 1.0 / (rrf_k + item.keyword_rank)

    ranked = sorted(
        fused.values(),
        key=lambda item: (
            -item.score,
            item.chunk.document.original_filename,
            item.chunk.chunk_index,
        ),
    )
    return ranked[:top_k]


def retrieve(
    *,
    workspace,
    question: str,
    mode: str = "hybrid",
    top_k: int | None = None,
    min_similarity: float | None = None,
    document_ids: Iterable[str] | None = None,
) -> list[RetrievedChunk]:
    """Single entry point used by the RAG service and evaluation scripts."""
    top_k = top_k or settings.RAG_TOP_K
    min_similarity = settings.RAG_MIN_SIMILARITY if min_similarity is None else min_similarity
    document_ids = list(document_ids) if document_ids else None

    if mode == "keyword":
        return keyword_search(
            workspace=workspace, question=question, top_k=top_k, document_ids=document_ids
        )
    if mode == "semantic":
        return semantic_search(
            workspace=workspace,
            question=question,
            top_k=top_k,
            min_similarity=min_similarity,
            document_ids=document_ids,
        )
    return hybrid_search(
        workspace=workspace,
        question=question,
        top_k=top_k,
        min_similarity=min_similarity,
        document_ids=document_ids,
    )
