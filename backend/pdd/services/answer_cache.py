import hashlib
import math
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Sequence

from django.conf import settings
from django.db import connection
from django.db.models import F
from django.utils import timezone
from pgvector.django import CosineDistance

from pdd.models import AnswerCache, LawReference


SPACE_RE = re.compile(r"\s+")
PUNCTUATION_RE = re.compile(r"(?<!\d)\.|\.(?!\d)|[^\w\s.]", re.UNICODE)


@dataclass(frozen=True)
class CachedAnswerPayload:
    status: str
    short_answer: str
    explanation: str
    official_clause: LawReference | None
    retrieval_score: float
    guardrail_decision: str
    guardrail_risk_score: float | None
    origin: str


class AnswerCacheService:
    def get_exact(
        self,
        question: str,
        language: str,
        experience_level: str,
    ) -> CachedAnswerPayload | None:
        normalized = normalize_question(question)
        entry = (
            self._base_queryset(language, experience_level)
            .filter(question_hash=question_hash(normalized))
            .first()
        )
        if entry is None or entry.normalized_question != normalized:
            return None
        if not self._is_current(entry):
            entry.delete()
            return None
        self._record_hit(entry)
        return self._payload(entry, "exact_cache")

    def get_semantic(
        self,
        query_embedding: Sequence[float],
        reference: LawReference,
        language: str,
        experience_level: str,
    ) -> CachedAnswerPayload | None:
        queryset = self._base_queryset(language, experience_level).filter(
            status="answered",
            law_reference=reference,
            source_hash=reference.source_hash,
            embedding_model=settings.OPENAI_EMBEDDING_MODEL,
            generation_model=settings.OPENAI_MODEL,
            query_embedding__isnull=False,
        )
        threshold = settings.PDD_SEMANTIC_CACHE_MIN_SIMILARITY
        if connection.vendor == "postgresql":
            entry = (
                queryset.annotate(distance=CosineDistance("query_embedding", query_embedding))
                .filter(distance__lte=1 - threshold)
                .order_by("distance")
                .first()
            )
        else:
            entry = self._nearest_in_python(queryset, query_embedding, threshold)
        if entry is None:
            return None
        if not self._is_current(entry):
            entry.delete()
            return None
        self._record_hit(entry)
        return self._payload(entry, "semantic_cache")

    def store(
        self,
        *,
        question: str,
        language: str,
        experience_level: str,
        query_embedding: Sequence[float] | None,
        status: str,
        short_answer: str,
        explanation: str,
        official_clause: LawReference | None,
        retrieval_score: float,
        guardrail_decision: str,
        guardrail_risk_score: float | None,
        generated: bool,
    ) -> None:
        normalized = normalize_question(question)
        if status == "no_source":
            ttl_seconds = settings.PDD_NO_SOURCE_CACHE_TTL_SECONDS
        elif status == "study":
            ttl_seconds = settings.PDD_FALLBACK_CACHE_TTL_SECONDS
        elif generated:
            ttl_seconds = settings.PDD_CACHE_TTL_SECONDS
        else:
            ttl_seconds = settings.PDD_FALLBACK_CACHE_TTL_SECONDS
        AnswerCache.objects.update_or_create(
            question_hash=question_hash(normalized),
            language=language,
            experience_level=experience_level,
            pipeline_version=settings.PDD_PIPELINE_VERSION,
            defaults={
                "normalized_question": normalized,
                "query_embedding": list(query_embedding) if query_embedding is not None else None,
                "embedding_model": (
                    settings.OPENAI_EMBEDDING_MODEL if query_embedding is not None else ""
                ),
                "status": status,
                "short_answer": short_answer,
                "explanation": explanation,
                "law_reference": official_clause,
                "source_hash": official_clause.source_hash if official_clause else "",
                "retrieval_score": retrieval_score,
                "guardrail_decision": guardrail_decision,
                "guardrail_risk_score": guardrail_risk_score,
                "generation_model": settings.OPENAI_MODEL if generated else "",
                "expires_at": timezone.now() + timedelta(seconds=ttl_seconds),
            },
        )

    def _base_queryset(self, language: str, experience_level: str):
        return AnswerCache.objects.select_related("law_reference").filter(
            language=language,
            experience_level=experience_level,
            pipeline_version=settings.PDD_PIPELINE_VERSION,
            expires_at__gt=timezone.now(),
        )

    @staticmethod
    def _nearest_in_python(queryset, query_embedding, threshold):
        best = None
        best_similarity = threshold
        for entry in queryset:
            similarity = cosine_similarity(entry.query_embedding, query_embedding)
            if similarity >= best_similarity:
                best = entry
                best_similarity = similarity
        return best

    @staticmethod
    def _is_current(entry: AnswerCache) -> bool:
        if entry.generation_model and entry.generation_model != settings.OPENAI_MODEL:
            return False
        if entry.law_reference is None:
            return True
        return entry.law_reference.is_active and entry.source_hash == entry.law_reference.source_hash

    @staticmethod
    def _record_hit(entry: AnswerCache) -> None:
        AnswerCache.objects.filter(pk=entry.pk).update(
            hit_count=F("hit_count") + 1,
            last_hit_at=timezone.now(),
        )

    @staticmethod
    def _payload(entry: AnswerCache, origin: str) -> CachedAnswerPayload:
        return CachedAnswerPayload(
            status=entry.status,
            short_answer=entry.short_answer,
            explanation=entry.explanation,
            official_clause=entry.law_reference,
            retrieval_score=entry.retrieval_score,
            guardrail_decision=entry.guardrail_decision,
            guardrail_risk_score=entry.guardrail_risk_score,
            origin=origin,
        )


def normalize_question(question: str) -> str:
    value = PUNCTUATION_RE.sub(" ", question.casefold().replace("ё", "е"))
    return SPACE_RE.sub(" ", value).strip()


def question_hash(normalized_question: str) -> str:
    return hashlib.sha256(normalized_question.encode("utf-8")).hexdigest()


def cosine_similarity(first: Sequence[float], second: Sequence[float]) -> float:
    first_values = [float(value) for value in first]
    second_values = [float(value) for value in second]
    if len(first_values) != len(second_values) or not first_values:
        return 0.0
    dot = sum(left * right for left, right in zip(first_values, second_values))
    first_norm = math.sqrt(sum(value * value for value in first_values))
    second_norm = math.sqrt(sum(value * value for value in second_values))
    if first_norm == 0 or second_norm == 0:
        return 0.0
    return dot / (first_norm * second_norm)
