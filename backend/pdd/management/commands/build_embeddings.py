import hashlib

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from pdd.models import LawReference
from pdd.services.chunks import parent_contexts
from pdd.services.embedding_service import OpenAIEmbeddingService, reference_embedding_text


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

        if options["limit"] is not None and options["limit"] < 1:
            raise CommandError("--limit must be positive.")

        # Resolve list headings once across the full document, including previously indexed rows.
        active = list(
            LawReference.objects.filter(is_active=True)
            .defer("embedding")
            .annotate(has_embedding=Q(embedding__isnull=False))
            .order_by("pk")
        )
        contexts = parent_contexts(active)
        references = []
        legacy = []
        for item in active:
            text = reference_embedding_text(item, contexts.get(item.pk, ()))
            input_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            current_source = (
                item.has_embedding
                and item.embedding_model == settings.OPENAI_EMBEDDING_MODEL
                and item.embedded_source_hash == item.source_hash
            )
            if current_source and not options["force"]:
                if item.embedding_context_hash == input_hash:
                    continue
                if not item.embedding_context_hash and text == reference_embedding_text(item):
                    # The previous format used exactly this input. Record its hash without an API call.
                    item.embedding_context_hash = input_hash
                    legacy.append(item)
                    continue
            item.embedding_context_hash = input_hash
            references.append(item)
            if len(references) == options["limit"]:
                break
        self.stdout.write(
            f"Embedding plan: {len(references)} active clauses with "
            f"{settings.OPENAI_EMBEDDING_MODEL}/{settings.OPENAI_EMBEDDING_DIMENSIONS}d."
        )
        if options["dry_run"]:
            return
        if legacy:
            LawReference.objects.filter(embedding_context_hash="").bulk_update(
                legacy, ["embedding_context_hash"], batch_size=options["batch_size"],
            )
        if not references:
            return

        service = OpenAIEmbeddingService()
        batch_size = options["batch_size"]
        completed = 0
        for offset in range(0, len(references), batch_size):
            batch = references[offset : offset + batch_size]
            vectors = service.embed_references(batch, contexts)
            for reference, vector in zip(batch, vectors, strict=True):
                reference.embedding = vector
                reference.embedding_model = settings.OPENAI_EMBEDDING_MODEL
                reference.embedded_source_hash = reference.source_hash
            LawReference.objects.bulk_update(
                batch,
                ["embedding", "embedding_model", "embedded_source_hash", "embedding_context_hash"],
                batch_size=batch_size,
            )
            completed += len(batch)
            self.stdout.write(f"Embedded {completed}/{len(references)} clauses.")

        self.stdout.write(self.style.SUCCESS(f"Vector index data is ready: {completed} clauses."))
