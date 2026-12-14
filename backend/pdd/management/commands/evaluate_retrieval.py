import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F

from pdd.models import LawReference
from pdd.services.embedding_service import OpenAIEmbeddingService, query_embedding_text
from pdd.services.learning_materials import SIGN_LOOKUP
from pdd.services.retrieval import hybrid_rank_references, is_out_of_scope


class Command(BaseCommand):
    help = "Evaluate retrieval against expected chapters and source fragments in CSV."

    def add_arguments(self, parser):
        parser.add_argument("path", type=Path)
        parser.add_argument("--hybrid", action="store_true", help="Use one paid batch of query embeddings.")
        parser.add_argument("--strict", action="store_true", help="Exit with an error if any expected label differs.")

    def handle(self, *args, **options):
        path: Path = options["path"]
        if not path.is_file():
            raise CommandError(f"Evaluation file does not exist: {path}")

        queryset = LawReference.objects.filter(is_active=True, language="ru")
        references = list(queryset)
        if not references:
            raise CommandError("Import the PDD snapshot before evaluation.")

        with path.open("r", encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source))
        vectors = {}
        if options["hybrid"]:
            indexed = queryset.filter(
                embedding__isnull=False,
                embedding_model=settings.OPENAI_EMBEDDING_MODEL,
                embedded_source_hash=F("source_hash"),
            )
            if not settings.OPENAI_API_KEY or not indexed.exists():
                raise CommandError("Hybrid evaluation requires an OpenAI key and indexed references.")
            questions = list(dict.fromkeys(
                row["question"] for row in rows
                if not is_out_of_scope(row["question"]) and not SIGN_LOOKUP.fullmatch(row["question"])
            ))
            embeddings = OpenAIEmbeddingService().embed_many([query_embedding_text(question) for question in questions])
            vectors = dict(zip(questions, embeddings, strict=True))

        chapter_hits = point_hits = point_total = 0
        for row in rows:
            question = row["question"]
            vector = vectors.get(question)
            matches = [] if is_out_of_scope(question) else hybrid_rank_references(question, references, vector)
            threshold = settings.PDD_HYBRID_MIN_SCORE if vector is not None else settings.PDD_RETRIEVAL_MIN_SCORE
            best = matches[0] if matches and matches[0].score >= threshold else None
            chapter = row["expected_chapter"].strip()
            anchors = {anchor.strip() for anchor in row.get("expected_anchors", "").split("|") if anchor.strip()}
            chapter_ok = chapter in best.reference.title if best else not chapter
            point_ok = bool(best and best.reference.paragraph in anchors)
            chapter_hits += chapter_ok
            point_total += bool(anchors)
            point_hits += point_ok
            if not chapter_ok or (anchors and not point_ok):
                actual = "no_source" if best is None else (
                    f"{best.reference.title} / {best.reference.paragraph} / {best.score:.2f}"
                )
                expected = " | ".join(sorted(anchors)) if anchors else chapter or "no_source"
                self.stdout.write(self.style.WARNING(f"{row['id']}: expected {expected}, got {actual}"))

        chapter_accuracy = chapter_hits / len(rows) if rows else 0
        point_accuracy = point_hits / point_total if point_total else 0
        self.stdout.write(f"Top-1 chapter accuracy: {chapter_hits}/{len(rows)} = {chapter_accuracy:.1%}")
        if point_total:
            self.stdout.write(f"Top-1 source paragraph accuracy: {point_hits}/{point_total} = {point_accuracy:.1%}")
        if options["strict"] and (chapter_hits != len(rows) or point_hits != point_total):
            raise CommandError("One or more expected retrieval results did not match.")
