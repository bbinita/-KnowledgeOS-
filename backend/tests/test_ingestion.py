import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.documents.ingestion.extraction import extract_document
from apps.documents.ingestion.pipeline import IngestionError, ingest_document_now
from apps.documents.models import Document, DocumentChunk
from apps.documents.storage import document_storage
from apps.documents.tasks import ingest_document

pytestmark = pytest.mark.django_db

SAMPLE_TEXT = """# Retrieval notes

Retrieval-augmented generation combines a retriever with a language model.
The retriever selects passages from a workspace; the model answers using only
those passages and must cite them.

## Embeddings

An embedding maps text to a vector. Cosine similarity compares vectors without
depending on their magnitude, which is why normalized embeddings are common.
"""


def test_pipeline_produces_ready_document_with_chunks(document_factory, workspace, user):
    document = document_factory(
        workspace=workspace,
        user=user,
        text=SAMPLE_TEXT,
        filename="retrieval.md",
    )

    document.refresh_from_db()
    assert document.status == Document.Status.READY
    assert document.page_count == 1
    assert document.processed_at is not None
    assert document.error_message == ""

    chunks = list(document.chunks.order_by("chunk_index"))
    assert chunks
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert len(chunk.embedding) == 384
        assert chunk.embedding_model == "deterministic-test-embedder"
        assert chunk.workspace_id == workspace.id
        assert chunk.content

    extracted = extract_document(
        document_storage.path(document.storage_key), mime_type=document.mime_type
    )
    for chunk in chunks:
        assert chunk.content == extracted.text[chunk.char_start : chunk.char_end]


def test_pipeline_is_idempotent_for_ready_documents(document_factory, workspace, user):
    document = document_factory(workspace=workspace, user=user, text=SAMPLE_TEXT)
    before = list(document.chunks.values_list("id", flat=True))

    again = ingest_document_now(str(document.id))

    assert again.status == Document.Status.READY
    assert list(document.chunks.values_list("id", flat=True)) == before


def test_forced_reingest_replaces_chunks(document_factory, workspace, user):
    document = document_factory(workspace=workspace, user=user, text=SAMPLE_TEXT)
    before = list(document.chunks.values_list("id", flat=True))

    ingest_document_now(str(document.id), force=True)

    after = list(document.chunks.values_list("id", flat=True))
    assert after
    assert set(after).isdisjoint(before)


def test_corrupt_pdf_marks_document_failed(workspace, user):
    from apps.documents.services import upload_document

    broken = SimpleUploadedFile(
        "broken.pdf",
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n",
        content_type="application/pdf",
    )
    document = upload_document(workspace=workspace, user=user, file=broken)

    with pytest.raises(IngestionError):
        ingest_document_now(str(document.id))

    document.refresh_from_db()
    assert document.status == Document.Status.FAILED
    assert document.error_message
    assert DocumentChunk.objects.filter(document=document).count() == 0


def test_celery_task_runs_with_eager_mode(document_factory, workspace, user):
    document = document_factory(workspace=workspace, user=user, text=SAMPLE_TEXT, ingest=False)

    result = ingest_document.apply(args=[str(document.id)], kwargs={"force": True}).get()

    document.refresh_from_db()
    assert document.status == Document.Status.READY
    assert result["status"] == Document.Status.READY


def test_upload_queues_ingestion_after_commit(
    auth_client, workspace, text_file, settings, monkeypatch, django_capture_on_commit_callbacks
):
    settings.INGEST_ON_UPLOAD = True
    calls = []
    monkeypatch.setattr(
        ingest_document,
        "delay",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    with django_capture_on_commit_callbacks(execute=True):
        response = auth_client.post(
            f"/api/v1/workspaces/{workspace.id}/documents/",
            {"file": text_file},
            format="multipart",
        )

    assert response.status_code == 201
    assert response.data["status"] == Document.Status.QUEUED
    assert calls
    document = Document.objects.get(pk=response.data["id"])
    assert document.status == Document.Status.QUEUED


def test_extraction_failure_is_not_partially_indexed(workspace, user, document_factory):
    document = document_factory(workspace=workspace, user=user, text=SAMPLE_TEXT)
    assert document.chunks.exists()

    # A reingest of a missing file must fail visibly and hide stale chunks from
    # retrieval by leaving the document out of `ready`.
    document_storage.delete(document.storage_key)
    with pytest.raises(IngestionError):
        ingest_document_now(str(document.id), force=True)

    document.refresh_from_db()
    assert document.status == Document.Status.FAILED
    assert "missing" in document.error_message.lower()
