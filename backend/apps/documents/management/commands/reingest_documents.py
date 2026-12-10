from django.core.management.base import BaseCommand, CommandError

from apps.documents.ingestion.pipeline import ingest_document_now
from apps.documents.models import Document
from apps.documents.tasks import ingest_document


class Command(BaseCommand):
    help = (
        "Queue or run ingestion again. Use this after changing the chunking "
        "configuration or the embedding model."
    )

    def add_arguments(self, parser):
        parser.add_argument("--document", help="Only this document UUID.")
        parser.add_argument("--workspace", help="Only documents in this workspace UUID.")
        parser.add_argument(
            "--include-ready",
            action="store_true",
            help="Re-process documents that are already ready (re-embedding).",
        )
        parser.add_argument(
            "--sync",
            action="store_true",
            help="Run in this process instead of sending Celery tasks.",
        )

    def handle(self, *args, **options):
        queryset = Document.objects.all()
        if options["document"]:
            queryset = queryset.filter(pk=options["document"])
        if options["workspace"]:
            queryset = queryset.filter(workspace_id=options["workspace"])
        if not options["include_ready"]:
            queryset = queryset.exclude(status=Document.Status.READY)

        document_ids = list(queryset.values_list("id", flat=True))
        if not document_ids:
            raise CommandError("No documents matched.")

        for document_id in document_ids:
            if options["sync"]:
                document = ingest_document_now(document_id, force=True)
                self.stdout.write(f"{document_id} -> {document.status}")
            else:
                ingest_document.delay(str(document_id), force=True)
                self.stdout.write(f"{document_id} -> queued")

        self.stdout.write(self.style.SUCCESS(f"Processed {len(document_ids)} document(s)."))
