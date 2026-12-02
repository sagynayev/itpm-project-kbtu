import hashlib
from collections import Counter
from urllib.parse import urlparse

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F

from pdd.models import AnswerCache, LawReference


TRUSTED_HOSTS = {"adilet.zan.kz", "old.adilet.zan.kz", "www.adilet.zan.kz"}


class Command(BaseCommand):
    help = "Audit official PDD coverage, hashes, vector coverage, and answer cache."

    def add_arguments(self, parser):
        parser.add_argument("--minimum-clauses", type=int, default=800)
        parser.add_argument("--require-embeddings", action="store_true")

    def handle(self, *args, **options):
        references = list(LawReference.objects.filter(is_active=True))
        invalid_hashes = [
            item.pk
            for item in references
            if item.source_hash != hashlib.sha256(item.text.encode("utf-8")).hexdigest()
        ]
        untrusted_sources = [
            item.pk
            for item in references
            if (urlparse(item.source_url).hostname or "").lower() not in TRUSTED_HOSTS
        ]
        empty_text = [item.pk for item in references if not item.text.strip()]
        anchor_counts = Counter((item.paragraph, item.language) for item in references)
        duplicate_anchors = [key for key, count in anchor_counts.items() if key[0] and count > 1]
        embedded = LawReference.objects.filter(
            is_active=True,
            embedding__isnull=False,
            embedding_model=settings.OPENAI_EMBEDDING_MODEL,
            embedded_source_hash=F("source_hash"),
        ).count()
        stale = LawReference.objects.filter(is_active=False).count()
        cache_entries = AnswerCache.objects.count()
        cache_hits = sum(AnswerCache.objects.values_list("hit_count", flat=True))

        self.stdout.write(f"Active clauses: {len(references)}")
        self.stdout.write(f"Inactive historical clauses: {stale}")
        self.stdout.write(f"Valid current embeddings: {embedded}/{len(references)}")
        self.stdout.write(f"Answer cache: {cache_entries} entries, {cache_hits} hits")
        self.stdout.write(f"Invalid hashes: {len(invalid_hashes)}")
        self.stdout.write(f"Untrusted sources: {len(untrusted_sources)}")
        self.stdout.write(f"Empty texts: {len(empty_text)}")
        self.stdout.write(f"Duplicate anchors: {len(duplicate_anchors)}")

        failures = []
        if len(references) < options["minimum_clauses"]:
            failures.append(
                f"only {len(references)} clauses, expected at least {options['minimum_clauses']}"
            )
        if invalid_hashes:
            failures.append(f"{len(invalid_hashes)} invalid source hashes")
        if untrusted_sources:
            failures.append(f"{len(untrusted_sources)} untrusted source URLs")
        if empty_text:
            failures.append(f"{len(empty_text)} empty clauses")
        if duplicate_anchors:
            failures.append(f"{len(duplicate_anchors)} duplicate source anchors")
        if options["require_embeddings"] and embedded != len(references):
            failures.append(f"embedding coverage is {embedded}/{len(references)}")
        if failures:
            raise CommandError("Knowledge-base audit failed: " + "; ".join(failures))
        self.stdout.write(self.style.SUCCESS("Knowledge-base audit passed."))
