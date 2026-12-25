import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings

from pdd.models import LawReference
from pdd.services.answer_service import (
    AnswerRequest,
    GeneratedAnswer,
    GroundedAnswerService,
    OpenAIAnswerGenerator,
    _extractive_result,
)
from pdd.services.retrieval import RetrievalMatch


class FakeResponses:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(output_text=json.dumps(self.payload, ensure_ascii=False))


class FakeClient:
    def __init__(self, payload):
        self.responses = FakeResponses(payload)


@override_settings(
    OPENAI_API_KEY="test-key",
    OPENAI_MODEL="gpt-6-luna",
    PDD_RETRIEVAL_MIN_SCORE=0.1,
)
class OpenAIAnswerServiceTests(TestCase):
    def setUp(self):
        self.reference = LawReference.objects.create(
            article_number="demo-ai",
            title="Глава 14. Пешеходные переходы",
            text=(
                "Водитель обязан уступить дорогу пешеходам, переходящим проезжую часть "
                "по нерегулируемому пешеходному переходу."
            ),
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#demo-ai",
            last_updated=date(2026, 1, 1),
        )
        self.request = AnswerRequest(
            question="Нужно ли уступать пешеходу на переходе?",
            user_id=1,
        )

    def test_uses_structured_grounded_generation(self):
        client = FakeClient(
            {
                "status": "answered",
                "short_answer": "Водитель обязан уступить дорогу пешеходам.",
                "explanation": (
                    "Это относится к пешеходам, переходящим проезжую часть "
                    "по нерегулируемому пешеходному переходу."
                ),
                "supporting_quote": self.reference.text,
            }
        )
        service = GroundedAnswerService(OpenAIAnswerGenerator(client=client))

        result = service.answer(self.request)

        self.assertEqual(result.status, "answered")
        self.assertEqual(result.guardrail_decision, "allow")
        self.assertIn("обязан уступить", result.short_answer)
        call = client.responses.calls[0]
        self.assertEqual(call["model"], "gpt-6-luna")
        self.assertEqual(call["reasoning"], {"effort": "none"})
        self.assertFalse(call["store"])
        self.assertEqual(call["text"]["format"]["type"], "json_schema")
        self.assertNotIn("tools", call)

    def test_basic_questions_with_different_wordings_reach_openai(self):
        opening = self.make_opening_clause()
        client = FakeClient({
            "status": "answered",
            "short_answer": "ПДД — это Правила дорожного движения.",
            "explanation": "Правила устанавливают единый порядок дорожного движения.",
            "supporting_quote": opening.text,
        })
        service = GroundedAnswerService(OpenAIAnswerGenerator(client=client))

        for question in ("Что такое ПДД?", "Подскажи, что такое ПДД?", "Привет, как расшифровывается ПДД?"):
            with self.subTest(question=question):
                result = service.answer(AnswerRequest(question, user_id=1))
                self.assertEqual(result.origin, "generated")
                self.assertEqual(result.official_clause, opening)
        self.assertEqual(len(client.responses.calls), 3)
        result = service.answer(AnswerRequest("Объясни BFS и DFS.", user_id=1))
        self.assertEqual(result.status, "no_source")
        self.assertEqual(result.attempts, 0)
        self.assertEqual(len(client.responses.calls), 3)

    def test_retry_searches_full_corpus_and_answers_original_question(self):
        question = "А когда человек на зебре?"
        reformulation = "Обязанность уступить дорогу пешеходам"
        source = self.reference

        class Tutor:
            def generate(self, request, references):
                if not request.refined_query:
                    return GeneratedAnswer("insufficient", "", "", "", reformulation)
                self.request = request
                self.sources = list(references)
                return GeneratedAnswer("answered", source.text, "", source.text)

        tutor = Tutor()
        with patch("pdd.services.answer_service._best_matches", side_effect=[
            [], [RetrievalMatch(source, 0.81, lexical_score=0.7)],
        ]) as search:
            service = GroundedAnswerService(tutor)
            result = service.answer(AnswerRequest(question, user_id=1))
            cached = service.answer(AnswerRequest(question, user_id=2))
        self.assertEqual([c.args[0].search_question for c in search.call_args_list], [question, reformulation])
        self.assertEqual(tutor.request.question, question)
        self.assertIn(source, tutor.sources)
        self.assertEqual((result.status, result.attempts, result.official_clause), ("answered", 2, source))
        self.assertEqual(cached.origin, "exact_cache")

    def test_unresolved_retry_asks_one_specific_question(self):
        class Tutor:
            def generate(self, request, references):
                return GeneratedAnswer("insufficient", "", "", "", "приоритет на перекрестке",
                                       "На перекрёстке есть регулировщик?")

        result = GroundedAnswerService(Tutor()).answer(AnswerRequest("Кто первый?", 1))
        self.assertEqual(result.status, "clarification")
        self.assertEqual(result.attempts, 2)
        self.assertIsNone(result.official_clause)
        self.assertIn("регулировщик", result.short_answer)

    def test_retry_reads_selected_short_chapter_even_when_both_searches_miss(self):
        source = self.reference

        class Tutor:
            def generate(self, request, references):
                if source in references:
                    return GeneratedAnswer("answered", source.text, "", source.text)
                return GeneratedAnswer("insufficient", "", "", "", "обязанности водителя",
                                       search_section=source.title)

        with patch("pdd.services.answer_service._best_matches", return_value=[]):
            result = GroundedAnswerService(Tutor()).answer(AnswerRequest("Кто уступает?", 1))
        self.assertEqual((result.official_clause, result.attempts), (source, 2))

    @override_settings(PDD_RETRIEVAL_MIN_SCORE=1.0)
    def test_study_questions_get_the_outline_even_without_a_matching_clause(self):
        self.make_opening_clause()
        for question, short_answer in (
            ("Скажи варианты как легко подготовиться к ПДД?", "Разбейте подготовку по темам справочника."),
            ("Сколько глав есть в ПДД?", "В основной части две главы."),
            ("Можешь простыми словами объяснить, зачем нужны ПДД?", "ПДД устанавливают единый порядок движения."),
        ):
            with self.subTest(question=question):
                client = FakeClient({
                    "status": "study",
                    "short_answer": short_answer,
                    "explanation": "Откройте оглавление.\nВыберите тему.",
                    "supporting_quote": "",
                })
                result = GroundedAnswerService(OpenAIAnswerGenerator(client=client)).answer(
                    AnswerRequest(question, user_id=1),
                )

                self.assertEqual(result.status, "study")
                self.assertEqual(result.origin, "generated")
                self.assertIsNone(result.official_clause)
                self.assertIn("\n", result.explanation)
                prompt = client.responses.calls[0]["input"]
                self.assertIn("Число глав в основной части — 2.", prompt)
                self.assertIn("Правила дорожного движения Республики Казахстан (ПДД)", prompt)
                self.assertIn("Глава 1. Общие положения", prompt)
                self.assertIn(question, prompt)

    def test_material_overview_gives_openai_only_the_selected_chapter(self):
        opening = self.make_opening_clause()
        concepts = LawReference.objects.create(
            article_number="2", paragraph="z23", title=opening.title,
            text="2. В настоящих Правилах используются следующие основные понятия:",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#z23",
            last_updated=opening.last_updated,
        )
        client = FakeClient({
            "status": "answered",
            "short_answer": "Правила устанавливают единый порядок дорожного движения в Республике Казахстан.",
            "explanation": "В разделе приводятся основные понятия.",
            "supporting_quote": opening.text,
        })
        result = GroundedAnswerService(OpenAIAnswerGenerator(client=client)).answer(
            AnswerRequest("Объясни раздел «Общие положения».", user_id=1),
        )

        self.assertEqual(result.origin, "generated")
        self.assertEqual(result.official_clause, opening)
        prompt = client.responses.calls[0]["input"]
        self.assertIn(opening.text, prompt)
        self.assertIn(concepts.text, prompt)
        self.assertNotIn(self.reference.text, prompt)

    def make_opening_clause(self):
        return LawReference.objects.create(
            article_number="1", paragraph="z22", title="Глава 1. Общие положения",
            text="1. Правила дорожного движения устанавливают единый порядок дорожного движения на всей территории Республики Казахстан.",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#z22",
            last_updated=date(2026, 11, 3),
        )

    def test_unverified_generation_falls_back_to_source_text(self):
        client = FakeClient(
            {
                "status": "answered",
                "short_answer": "Можно ехать без ограничений.",
                "explanation": "Так безопаснее и быстрее.",
                "supporting_quote": "Этой цитаты нет в официальном пункте.",
            }
        )
        service = GroundedAnswerService(OpenAIAnswerGenerator(client=client))

        result = service.answer(self.request)

        self.assertEqual(result.status, "answered")
        self.assertEqual(result.attempts, 2)
        self.assertIn("Водитель обязан уступить", result.short_answer)

    def test_insufficient_generation_does_not_present_rejected_source(self):
        client = FakeClient(
            {
                "status": "insufficient",
                "short_answer": "",
                "explanation": "",
                "supporting_quote": "",
            }
        )
        result = GroundedAnswerService(OpenAIAnswerGenerator(client=client)).answer(
            self.request
        )

        self.assertEqual(result.status, "no_source")
        self.assertIsNone(result.official_clause)

    def test_expands_parent_clause_with_sibling_subpoints(self):
        parent = LawReference.objects.create(
            article_number="87",
            title="Глава 12. Остановка и стоянка",
            text="87. Остановка запрещается:",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#parent",
            last_updated=date(2026, 1, 1),
        )
        child = LawReference.objects.create(
            article_number="87",
            paragraph="child",
            title=parent.title,
            text="На пересечении дорог и ближе тридцати метров остановка запрещается.",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#child",
            last_updated=date(2026, 1, 1),
        )
        client = FakeClient(
            {
                "status": "answered",
                "short_answer": "Ближе тридцати метров остановка запрещается.",
                "explanation": "Это ограничение действует у пересечения дорог.",
                "supporting_quote": child.text,
            }
        )

        result = GroundedAnswerService(OpenAIAnswerGenerator(client=client)).answer(
            AnswerRequest(
                question="Где запрещена остановка возле перекрестка?",
                user_id=1,
            )
        )

        self.assertEqual(result.status, "answered")
        self.assertEqual(result.official_clause, child)
        prompt = client.responses.calls[0]["input"]
        self.assertIn(parent.text, prompt)
        self.assertIn(child.text, prompt)


@override_settings(OPENAI_API_KEY="", PDD_RETRIEVAL_MIN_SCORE=0.1)
class OpenAIFallbackTests(TestCase):
    def test_extractive_fallback_keeps_related_list_subpoints(self):
        parent = LawReference.objects.create(
            article_number="87",
            title="Глава 12. Остановка и стоянка",
            text="Остановка запрещается:",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#list-parent",
            last_updated=date(2026, 1, 1),
        )
        first = LawReference.objects.create(
            article_number="87",
            paragraph="1",
            title=parent.title,
            text="На железнодорожных переездах.",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#list-1",
            last_updated=date(2026, 1, 1),
        )
        second = LawReference.objects.create(
            article_number="87",
            paragraph="2",
            title=parent.title,
            text="Ближе тридцати метров от перекрестка.",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#list-2",
            last_updated=date(2026, 1, 1),
        )

        result = _extractive_result(
            RetrievalMatch(reference=first, score=0.9),
            attempts=2,
            context_references=[parent, first, second],
        )

        self.assertEqual(result.status, "answered")
        self.assertIn(parent.text, result.short_answer)
        self.assertIn(first.text, result.short_answer)
        self.assertIn(second.text, result.short_answer)

    def test_missing_key_keeps_deterministic_answer_available(self):
        reference = LawReference.objects.create(
            article_number="fallback",
            title="Глава 12. Остановка",
            text="Остановка запрещается в указанном официальном месте.",
            source_url="https://old.adilet.zan.kz/rus/docs/V2300033003#fallback",
            last_updated=date(2026, 1, 1),
        )

        result = GroundedAnswerService().answer(
            AnswerRequest(question="Где запрещается остановка?", user_id=1)
        )

        self.assertEqual(result.status, "answered")
        self.assertEqual(result.official_clause, reference)
        self.assertIn("без пересказа модели", result.explanation)
