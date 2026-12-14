from datetime import date

from django.test import TestCase, override_settings

from pdd.models import AnswerCache, LawReference
from pdd.services.answer_service import (
    AnswerRequest,
    GeneratedAnswer,
    GroundedAnswerService,
)


VECTOR = [1.0] + [0.0] * 767


class StaticEmbedder:
    def __init__(self):
        self.calls = []

    def embed_query(self, question):
        self.calls.append(question)
        return VECTOR


class CountingGenerator:
    def __init__(self):
        self.calls = 0

    def generate(self, request, references):
        self.calls += 1
        reference = references[0]
        return GeneratedAnswer(
            status="answered",
            short_answer="Водитель обязан уступить дорогу пешеходам.",
            explanation=(
                "Пешеходы переходят проезжую часть по нерегулируемому "
                "пешеходному переходу."
            ),
            supporting_quote=reference.text,
        )


@override_settings(
    OPENAI_API_KEY="test-key",
    OPENAI_EMBEDDING_MODEL="text-embedding-3-small",
    OPENAI_EMBEDDING_DIMENSIONS=768,
    PDD_RETRIEVAL_MIN_SCORE=0.1,
    PDD_HYBRID_MIN_SCORE=0.3,
    PDD_GENERATED_MAX_UNSUPPORTED_RATIO=0.5,
)
class HybridCacheTests(TestCase):
    def setUp(self):
        self.reference = LawReference.objects.create(
            article_number="14.1",
            title="Глава 14. Пешеходные переходы",
            text=(
                "Водитель обязан уступить дорогу пешеходам, переходящим проезжую часть "
                "по нерегулируемому пешеходному переходу."
            ),
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#test-cache",
            last_updated=date(2026, 1, 1),
            source_hash="source-v1",
            embedding=VECTOR,
            embedding_model="text-embedding-3-small",
            embedded_source_hash="source-v1",
        )
        self.embedder = StaticEmbedder()
        self.generator = CountingGenerator()

    def test_normalized_exact_cache_skips_embedding_and_generation(self):
        service = GroundedAnswerService(self.generator, self.embedder)
        first = service.answer(
            AnswerRequest("Нужно ли уступить пешеходу?", user_id=1)
        )
        second = service.answer(
            AnswerRequest("  НУЖНО ЛИ УСТУПИТЬ ПЕШЕХОДУ!!! ", user_id=2)
        )

        self.assertEqual(first.origin, "generated")
        self.assertEqual(second.origin, "exact_cache")
        self.assertEqual(self.generator.calls, 1)
        self.assertEqual(len(self.embedder.calls), 1)
        self.assertEqual(AnswerCache.objects.get().hit_count, 1)

    def test_semantic_cache_skips_second_generation(self):
        service = GroundedAnswerService(self.generator, self.embedder)
        service.answer(AnswerRequest("Нужно ли уступить пешеходу?", user_id=1))
        result = service.answer(
            AnswerRequest("Обязан ли водитель пропустить человека на зебре?", user_id=2)
        )

        self.assertEqual(result.origin, "semantic_cache")
        self.assertEqual(self.generator.calls, 1)
        self.assertEqual(len(self.embedder.calls), 2)

    def test_out_of_scope_question_uses_no_ai_calls(self):
        result = GroundedAnswerService(self.generator, self.embedder).answer(
            AnswerRequest("Какой штраф за парковку?", user_id=1)
        )

        self.assertEqual(result.status, "no_source")
        self.assertEqual(self.generator.calls, 0)
        self.assertEqual(self.embedder.calls, [])
        self.assertEqual(AnswerCache.objects.count(), 1)

    def test_conversation_and_sign_lookup_use_no_ai_calls(self):
        sign = LawReference.objects.create(
            article_number="199",
            paragraph="z611",
            title="Глава 2. Знаки приоритета",
            text='2.5 "Движение без остановки запрещено". Водитель останавливается перед стоп-линией.',
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#z611",
            last_updated=date(2026, 1, 1),
        )
        service = GroundedAnswerService(self.generator, self.embedder)
        for question in ("Привет! 👋", "Привет, на что ты умеешь отвечать?", "На какие вопросы ты отвечаешь?"):
            with self.subTest(question=question):
                result = service.answer(AnswerRequest(question, user_id=1))
                self.assertEqual(result.status, "info")
                self.assertIn("Әділет", result.short_answer)
                self.assertIsNone(result.official_clause)

        result = service.answer(AnswerRequest("Привет, что означает знак 2.5?", user_id=1))
        self.assertEqual(result.official_clause, sign)
        self.assertIn("стоп-линией", result.short_answer)
        result = service.answer(AnswerRequest("Что означает знак 7.99?", user_id=1))
        self.assertEqual(result.status, "no_source")
        self.assertEqual(self.generator.calls, 0)
        self.assertEqual(self.embedder.calls, [])

    def test_source_change_invalidates_exact_cache(self):
        service = GroundedAnswerService(self.generator, self.embedder)
        request = AnswerRequest("Нужно ли уступить пешеходу?", user_id=1)
        service.answer(request)
        self.reference.source_hash = "source-v2"
        self.reference.save(update_fields=["source_hash"])

        result = service.answer(request)

        self.assertNotEqual(result.origin, "exact_cache")
        self.assertEqual(self.generator.calls, 2)

    def test_weak_vector_match_is_not_an_answer_when_sources_are_insufficient(self):
        class InsufficientGenerator:
            def generate(self, request, references):
                return GeneratedAnswer("insufficient", "", "", "")

        service = GroundedAnswerService(InsufficientGenerator(), self.embedder)
        result = service.answer(AnswerRequest("Полезны ли печеньки?", user_id=1))
        self.assertEqual(result.status, "no_source")
        self.assertIsNone(result.official_clause)
