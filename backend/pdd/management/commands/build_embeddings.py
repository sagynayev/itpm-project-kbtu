from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Q

from pdd.models import LawReference
from pdd.services.embedding_service import OpenAIEmbeddingService


class Command(BaseCommand):
    help = "Build or refresh pgvector embeddings for active official PDD clauses."

    def add_arguments(self, parser):
        parser.add_argument("--batch-size", type=int, default=64)
        parser.add_argument("--limit", type=int)
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        if settings.OPENAI_EMBEDDING_DIMENSIONS != 768:
            raise CommandError(
                "OPENAI_EMBEDDING_DIMENSIONS must remain 768 for the current database schema."
            )
        if not settings.OPENAI_API_KEY and not options["dry_run"]:
            raise CommandError("OPENAI_API_KEY is required to build embeddings.")
        if options["batch_size"] < 1 or options["batch_size"] > 256:
            raise CommandError("--batch-size must be between 1 and 256.")

        queryset = LawReference.objects.filter(is_active=True).order_by("pk")
        if not options["force"]:
            queryset = queryset.filter(
                Q(embedding__isnull=True)
                | ~Q(embedding_model=settings.OPENAI_EMBEDDING_MODEL)
                | ~Q(embedded_source_hash=F("source_hash"))
            )
        if options["limit"]:
            queryset = queryset[: options["limit"]]
        references = list(queryset)
        self.stdout.write(
            f"Embedding plan: {len(references)} active clauses with "
            f"{settings.OPENAI_EMBEDDING_MODEL}/{settings.OPENAI_EMBEDDING_DIMENSIONS}d."
        )
        if options["dry_run"] or not references:
            return

        service = OpenAIEmbeddingService()
        batch_size = options["batch_size"]
        completed = 0
        for offset in range(0, len(references), batch_size):
            batch = references[offset : offset + batch_size]
            vectors = service.embed_references(batch)
            for reference, vector in zip(batch, vectors):
                reference.embedding = vector
                reference.embedding_model = settings.OPENAI_EMBEDDING_MODEL
                reference.embedded_source_hash = reference.source_hash
            LawReference.objects.bulk_update(
                batch,
                ["embedding", "embedding_model", "embedded_source_hash"],
                batch_size=batch_size,
            )
            completed += len(batch)
            self.stdout.write(f"Embedded {completed}/{len(references)} clauses.")

        self.stdout.write(self.style.SUCCESS(f"Vector index data is ready: {completed} clauses."))
