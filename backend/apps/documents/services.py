import hashlib
import logging
from pathlib import Path

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.common.exceptions import Conflict

from .models import Document
from .storage import document_storage
from .validators import UploadValidationError, validate_upload

logger = logging.getLogger("apps.documents")


def sha256_of(file) -> str:
    digest = hashlib.sha256()
    for chunk in file.chunks():
        digest.update(chunk)
    file.seek(0)
    return digest.hexdigest()


@transaction.atomic
def upload_document(*, workspace, user, file) -> Document:
    """Validate, de-duplicate and persist one uploaded file.

    Order matters: validation and checksumming happen before anything touches
    disk, so a rejected upload leaves no trace.
    """
    try:
        mime_type = validate_upload(file)
    except UploadValidationError as exc:
        raise ValidationError({"file": [exc.message]}) from exc

    checksum = sha256_of(file)
    existing = (
        Document.objects.filter(workspace=workspace, checksum_sha256=checksum).only("id").first()
    )
    if existing is not None:
        raise Conflict(
            "This document already exists in the workspace.",
            extra={"existing_document_id": str(existing.id)},
        )

    document = Document(
        workspace=workspace,
        uploaded_by=user,
        original_filename=Path(file.name).name[:255],
        mime_type=mime_type,
        size_bytes=file.size,
        checksum_sha256=checksum,
        status=Document.Status.UPLOADED,
    )

    storage_key = document_storage.save(
        workspace_id=workspace.id,
        document_id=document.id,
        filename=file.name,
        file=file,
    )
    document.storage_key = storage_key

    try:
        document.save()
    except IntegrityError as exc:
        # Concurrent duplicate uploads: the unique constraint is the source of
        # truth, the earlier existence check is just a nicer error path.
        document_storage.delete(storage_key)
        raise Conflict("This document already exists in the workspace.") from exc
    except Exception:
        document_storage.delete(storage_key)
        raise

    logger.info(
        "document.uploaded",
        extra={
            "document_id": str(document.id),
            "workspace_id": str(workspace.id),
            "size_bytes": document.size_bytes,
            "mime_type": document.mime_type,
        },
    )
    return document


def delete_document(document: Document) -> None:
    storage_key = document.storage_key
    document.delete()
    document_storage.delete(storage_key)
