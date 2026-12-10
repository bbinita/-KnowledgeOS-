"""Loading and seeding the hand-checked evaluation corpus.

The dataset is shipped in the repository and is the single source of truth for
both retrieval-only and end-to-end evaluation commands. Seeding creates real
documents, chunks and vectors through the same chunking and embedding code used
by ingestion; nothing is inserted as a shortcut.
"""

import json
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model

from apps.documents.ingestion.chunking import ChunkingConfig, chunk_document
from apps.documents.ingestion.extraction import (
    ExtractedDocument,
    ExtractedPage,
    normalize_text,
)
from apps.documents.models import Document, DocumentChunk
from apps.integrations.embeddings import get_embedding_provider
from apps.workspaces.services import create_workspace


class DatasetError(Exception):
    """A malformed or missing evaluation dataset."""


def default_dataset_path() -> Path:
    return Path(settings.BASE_DIR) / "apps" / "evaluation" / "data" / "retrieval-dataset.json"


def dataset_file_name(path: str | Path | None = None) -> str:
    return Path(path).name if path else default_dataset_path().name


def load_dataset(path: str | Path | None = None) -> dict:
    dataset_path = Path(path) if path else default_dataset_path()
    if not dataset_path.is_file():
        raise DatasetError(f"Dataset not found: {dataset_path}")
    try:
        dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatasetError(f"Dataset is not valid JSON: {exc}") from exc
    validate_dataset(dataset)
    return dataset


def validate_dataset(dataset: dict) -> None:
    if not dataset.get("documents") or not dataset.get("questions"):
        raise DatasetError("The dataset needs non-empty `documents` and `questions` arrays.")

    filenames = {item["filename"] for item in dataset["documents"]}
    for item in dataset["questions"]:
        answerable = item.get("answerable", True)
        if answerable:
            if item.get("expected_document") not in filenames:
                raise DatasetError(
                    f"Question refers to unknown document: {item.get('expected_document')!r}"
                )
        elif item.get("expected_document") not in (None, ""):
            raise DatasetError("Unanswerable questions must not name an expected document.")


def seed_evaluation_workspace(dataset: dict, config: ChunkingConfig):
    """Create a throwaway user/workspace and insert the corpus with real vectors.

    Returns `(user, workspace, chunk_count)`. The caller is responsible for
    deleting both rows and any uploaded files (there are no files here, but the
    same helper is used by commands that roll the transaction back).
    """
    User = get_user_model()
    suffix = uuid.uuid4().hex[:10]
    user = User.objects.create_user(
        email=f"retrieval-eval-{suffix}@example.invalid",
        password=uuid.uuid4().hex,
    )
    workspace = create_workspace(owner=user, name=f"Retrieval evaluation {suffix}")
    provider = get_embedding_provider()

    chunk_count = 0
    for payload in dataset["documents"]:
        text = normalize_text(payload["text"])
        page = ExtractedPage(number=1, text=text, char_start=0, char_end=len(text))
        extracted = ExtractedDocument(
            text=text,
            pages=[page],
            page_count=1,
            metadata={"evaluation": True},
        )
        drafts = chunk_document(extracted, config)
        vectors = provider.embed_documents([draft.content for draft in drafts])
        document = Document.objects.create(
            workspace=workspace,
            original_filename=payload["filename"],
            storage_key=f"evaluation/{suffix}/{payload['filename']}",
            mime_type="text/markdown",
            size_bytes=len(text.encode("utf-8")),
            checksum_sha256=f"{suffix}{uuid.uuid4().hex}"[:64],
            status=Document.Status.READY,
            page_count=1,
            metadata={"evaluation": True},
        )
        DocumentChunk.objects.bulk_create(
            [
                DocumentChunk(
                    document=document,
                    workspace=workspace,
                    chunk_index=draft.chunk_index,
                    content=draft.content,
                    token_count=draft.token_count,
                    page_start=draft.page_start,
                    page_end=draft.page_end,
                    char_start=draft.char_start,
                    char_end=draft.char_end,
                    embedding=vector,
                    embedding_model=provider.model_name,
                    metadata={"evaluation": True},
                )
                for draft, vector in zip(drafts, vectors, strict=True)
            ]
        )
        chunk_count += len(drafts)

    return user, workspace, chunk_count


def cleanup_evaluation_workspace(user, workspace) -> None:
    from apps.workspaces.services import delete_workspace

    if workspace is not None:
        delete_workspace(workspace)
    if user is not None:
        user.delete()
