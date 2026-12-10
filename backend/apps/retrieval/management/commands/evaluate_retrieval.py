import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.documents.ingestion.chunking import ChunkingConfig
from apps.evaluation.dataset import (
    DatasetError,
    load_dataset,
    seed_evaluation_workspace,
)
from apps.evaluation.metrics import aggregate_retrieval, relevant_chunk_ids, score_retrieval
from apps.retrieval.services import retrieve

MODES = ("semantic", "keyword", "hybrid")


class Command(BaseCommand):
    help = (
        "Measure retrieval on a hand-checked JSON dataset. The command seeds a "
        "temporary workspace and rolls it back; it never leaves data behind. "
        "Use `evaluate_quality` for stored runs and answer metrics."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dataset",
            default=None,
            help="Path to the evaluation JSON file.",
        )
        parser.add_argument("--top-k", type=int, default=5)
        parser.add_argument("--chunk-size", type=int, default=settings.CHUNK_SIZE_CHARS)
        parser.add_argument("--overlap", type=int, default=settings.CHUNK_OVERLAP_CHARS)
        parser.add_argument(
            "--modes",
            default="semantic,hybrid,keyword",
            help="Comma-separated subset of semantic,hybrid,keyword.",
        )
        parser.add_argument("--json", action="store_true", help="Print machine-readable results.")

    def handle(self, *args, **options):
        try:
            dataset = load_dataset(options["dataset"])
        except DatasetError as exc:
            raise CommandError(str(exc)) from exc

        modes = [mode.strip() for mode in options["modes"].split(",") if mode.strip()]
        if not modes or any(mode not in MODES for mode in modes):
            raise CommandError(f"--modes must be a subset of {', '.join(MODES)}.")

        config = ChunkingConfig(
            size_chars=options["chunk_size"],
            overlap_chars=options["overlap"],
            min_chars=settings.CHUNK_MIN_CHARS,
            respect_page_boundaries=settings.CHUNK_RESPECT_PAGE_BOUNDARIES,
        ).validated()

        with transaction.atomic():
            _user, workspace, chunk_count = seed_evaluation_workspace(dataset, config)
            results = {
                mode: self._evaluate(dataset, workspace, mode, options["top_k"]) for mode in modes
            }
            transaction.set_rollback(True)

        if options["json"]:
            self.stdout.write(
                json.dumps(
                    {
                        "dataset": dataset.get("name"),
                        "documents": len(dataset["documents"]),
                        "chunks": chunk_count,
                        "chunk_size": config.size_chars,
                        "overlap": config.overlap_chars,
                        "top_k": options["top_k"],
                        "results": results,
                    },
                    indent=2,
                )
            )
            return

        self.stdout.write(
            f"Dataset: {dataset.get('name')} · {len(dataset['documents'])} documents · "
            f"{chunk_count} chunks · size {config.size_chars} / overlap {config.overlap_chars}"
        )
        self.stdout.write("")
        self.stdout.write(
            f"{'mode':<12}{'precision@k':<14}{'recall@k':<12}{'mrr@k':<10}{'hit@k':<8}"
        )
        for mode in modes:
            summary = results[mode]["summary"]
            self.stdout.write(
                f"{mode:<12}{summary['precision']:<14.3f}{summary['recall']:<12.3f}"
                f"{summary['mrr']:<10.3f}{summary['hit_rate']:<8.3f}"
            )

    def _evaluate(self, dataset, workspace, mode: str, top_k: int) -> dict:
        rows = []
        per_question = []
        for item in dataset["questions"]:
            if not item.get("answerable", True):
                continue
            total_relevant = len(relevant_chunk_ids(workspace, item))
            retrieved = retrieve(
                workspace=workspace,
                question=item["question"],
                mode=mode,
                top_k=top_k,
                min_similarity=0.0,
            )
            scored = score_retrieval(retrieved, item, total_relevant)
            rows.append(scored)
            per_question.append({"question": item["question"], **scored})
        return {"summary": aggregate_retrieval(rows), "questions": per_question}
