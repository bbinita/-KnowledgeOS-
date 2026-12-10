import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.evaluation.dataset import DatasetError, dataset_file_name, load_dataset
from apps.evaluation.services import run_evaluation


class Command(BaseCommand):
    help = (
        "Run a stored evaluation of retrieval, answer quality and citation safety "
        "on the hand-checked dataset. The corpus is seeded with real embeddings and "
        "removed afterwards; the evaluation run remains."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dataset", default=None, help="Path to the evaluation JSON.")
        parser.add_argument("--top-k", type=int, default=5)
        parser.add_argument("--chunk-size", type=int, default=settings.CHUNK_SIZE_CHARS)
        parser.add_argument("--overlap", type=int, default=settings.CHUNK_OVERLAP_CHARS)
        parser.add_argument(
            "--modes",
            default="semantic,hybrid,keyword",
            help="Comma-separated retrieval modes to compare.",
        )
        parser.add_argument(
            "--answer-mode",
            default="hybrid",
            choices=["semantic", "hybrid", "keyword"],
            help="Retrieval mode used for the answer-quality pass.",
        )
        parser.add_argument(
            "--answers",
            action="store_true",
            help="Generate answers and (unless --no-judge) score them with the provider.",
        )
        parser.add_argument(
            "--no-judge",
            action="store_true",
            help="Generate answers but skip LLM-as-judge scoring.",
        )
        parser.add_argument(
            "--sleep",
            type=float,
            default=1.5,
            help="Seconds between provider calls to respect free-tier rate limits.",
        )
        parser.add_argument(
            "--user",
            default=None,
            help="Email of the staff user to attribute the run to.",
        )
        parser.add_argument("--json", action="store_true")

    def handle(self, *args, **options):
        try:
            dataset = load_dataset(options["dataset"])
        except DatasetError as exc:
            raise CommandError(str(exc)) from exc

        modes = [mode.strip() for mode in options["modes"].split(",") if mode.strip()]
        if not modes or any(mode not in {"semantic", "hybrid", "keyword"} for mode in modes):
            raise CommandError("--modes must be a subset of semantic,hybrid,keyword.")

        actor = self._actor(options["user"])
        config = {
            "dataset": dataset_file_name(options["dataset"]),
            "top_k": options["top_k"],
            "chunk_size": options["chunk_size"],
            "overlap": options["overlap"],
            "min_chars": settings.CHUNK_MIN_CHARS,
            "respect_page_boundaries": settings.CHUNK_RESPECT_PAGE_BOUNDARIES,
            "embedding_model": settings.EMBEDDING_MODEL,
            "chat_model": settings.OPENAI_CHAT_MODEL,
        }

        try:
            run = run_evaluation(
                dataset=dataset,
                config=config,
                modes=modes,
                retrieval_mode=options["answer_mode"],
                top_k=options["top_k"],
                evaluate_answers=options["answers"],
                use_judge=not options["no_judge"],
                sleep_seconds=max(0.0, options["sleep"]),
                actor=actor,
            )
        except Exception as exc:  # command boundary: print a clean failure
            raise CommandError(f"Evaluation failed: {exc}") from exc

        if options["json"]:
            self.stdout.write(
                json.dumps(
                    {
                        "run_id": str(run.id),
                        "dataset": run.dataset_name,
                        "config": run.config,
                        "retrieval": run.retrieval_metrics,
                        "answers": run.answer_metrics,
                    },
                    indent=2,
                )
            )
            return

        self.stdout.write(f"Run {run.id} · {run.dataset_name} · {run.status}")
        self.stdout.write("")
        self.stdout.write(f"{'mode':<12}{'precision@k':<14}{'recall@k':<12}{'mrr':<8}{'hit':<8}")
        for mode, data in run.retrieval_metrics.items():
            summary = data["summary"]
            self.stdout.write(
                f"{mode:<12}{summary['precision']:<14.3f}{summary['recall']:<12.3f}"
                f"{summary['mrr']:<8.3f}{summary['hit_rate']:<8.3f}"
            )

        answers = run.answer_metrics.get("summary") if run.answer_metrics else None
        if answers:
            self.stdout.write("")
            self.stdout.write(
                f"answers: {answers['answered']}/{answers['questions']} answered · "
                f"insufficient {answers['insufficient_evidence']} · failed {answers['failed']}"
            )
            self.stdout.write(
                f"insufficient-accuracy: {self._fmt(answers['insufficient_accuracy'])} · "
                f"citation-precision: {self._fmt(answers['citation_precision'])}"
            )
            self.stdout.write(
                f"judge(n={answers['judged']}): "
                f"faithfulness {self._fmt(answers['faithfulness'])} · "
                f"relevance {self._fmt(answers['relevance'])} · "
                f"completeness {self._fmt(answers['completeness'])} · "
                f"citation-support {self._fmt(answers['citation_support'])}"
            )

    @staticmethod
    def _fmt(value) -> str:
        return "n/a" if value is None else f"{value:.3f}"

    @staticmethod
    def _actor(email: str | None):
        User = get_user_model()
        if email:
            user = User.objects.filter(email=email).first()
            if user is None:
                raise CommandError(f"No user with email {email}.")
            return user
        return User.objects.filter(is_staff=True).order_by("id").first()
