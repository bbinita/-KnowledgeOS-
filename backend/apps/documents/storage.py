import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger("apps.documents")


class DocumentStorage:
    """Local filesystem storage behind a small interface.

    Why an interface at all: Phase 5 may move files to S3-compatible object
    storage. Keeping save/open/delete in one class means that change does not
    leak into services or views.

    Files are stored under an opaque UUID path and never served by Django's
    static handler; downloads go through an authorized API view.
    """

    def __init__(self, root: Path | None = None):
        self.root = Path(root or settings.DOCUMENTS_ROOT)

    @staticmethod
    def build_key(*, workspace_id, document_id, filename: str) -> str:
        return f"workspaces/{workspace_id}/{document_id}/{filename}"

    def save(self, *, workspace_id, document_id, filename: str, file) -> str:
        from .validators import _safe_name

        safe_name = _safe_name(filename)
        key = self.build_key(workspace_id=workspace_id, document_id=document_id, filename=safe_name)
        destination = self.path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)

        with destination.open("wb") as handle:
            for chunk in file.chunks():
                handle.write(chunk)
        file.seek(0)
        return key

    def path(self, key: str) -> Path:
        root = self.root.resolve()
        candidate = (root / key).resolve()
        if candidate != root and root not in candidate.parents:
            raise ValueError(f"Invalid storage key: {key!r}")
        return candidate

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def delete(self, key: str) -> None:
        try:
            path = self.path(key)
            path.unlink(missing_ok=True)
            # Remove now-empty per-document/workspace directories.
            for parent in path.parents:
                if parent == self.root.resolve() or self.root.resolve() not in parent.parents:
                    break
                try:
                    parent.rmdir()
                except OSError:
                    break
        except (ValueError, OSError):
            logger.warning("Could not delete stored document", extra={"storage_key": key})


document_storage = DocumentStorage()
