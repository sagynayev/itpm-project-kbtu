from datetime import date

from django.test import TestCase

from pdd.models import LawReference
from pdd.services.retrieval import rank_references


class RetrievalTests(TestCase):
    def setUp(self):
        self.priority = LawReference.objects.create(
            article_number="demo-1",
            title="Проезд перекрёстка",
            text="Демонстрационный текст про приоритет на перекрёстке.",
            source_url="https://example.test/demo-1",
            last_updated=date(2026, 1, 1),
        )
        self.parking = LawReference.objects.create(
            article_number="demo-2",
            title="Остановка и стоянка",
            text="Демонстрационный текст про место стоянки.",
            source_url="https://example.test/demo-2",
            last_updated=date(2026, 1, 1),
        )

    def test_best_matching_reference_is_first(self):
        matches = rank_references(
            "У кого приоритет на перекрёстке?",
            LawReference.objects.all(),
        )

        self.assertEqual(matches[0].reference, self.priority)
        self.assertGreater(matches[0].score, 0)

    def test_no_shared_terms_returns_no_matches(self):
        matches = rank_references("Совсем посторонний запрос", LawReference.objects.all())

        self.assertEqual(matches, [])

    def test_red_signal_intent_is_routed_to_traffic_lights(self):
        red_signal = LawReference.objects.create(
            article_number="24",
            title="Глава 5. Сигналы светофора и регулировщика",
            text="Красный сигнал запрещает движение.",
            source_url="https://example.test/red",
            last_updated=date(2026, 1, 1),
        )
        LawReference.objects.create(
            article_number="57",
            title="Глава 8. Маневрирование",
            text="Водитель, намеревающийся повернуть, занимает соответствующую полосу.",
            source_url="https://example.test/turn",
            last_updated=date(2026, 1, 1),
        )

        matches = rank_references("Можно ли повернуть на красный?", LawReference.objects.all())

        self.assertEqual(matches[0].reference, red_signal)

    def test_stopping_near_intersection_is_routed_to_stopping_chapter(self):
        stopping = LawReference.objects.create(
            article_number="87",
            title="Глава 12. Остановка и стоянка",
            text="Остановка запрещается ближе тридцати метров от края перекрестка.",
            source_url="https://example.test/stopping",
            last_updated=date(2026, 1, 1),
        )
        LawReference.objects.create(
            article_number="92",
            title="Глава 13. Проезд перекрестков",
            text="Запрещается выезд на перекресток при заторе.",
            source_url="https://example.test/intersection",
            last_updated=date(2026, 1, 1),
        )

        matches = rank_references(
            "Где можно остановиться возле перекрестка?",
            LawReference.objects.all(),
        )

        self.assertEqual(matches[0].reference, stopping)

    def test_unregulated_intersection_prefers_priority_rule(self):
        priority = LawReference.objects.create(
            article_number="103",
            title="Глава 13. Проезд перекрестков",
            text=(
                "На перекрестке равнозначных дорог водитель уступает дорогу "
                "транспортным средствам, приближающимся справа."
            ),
            source_url="https://example.test/priority",
            last_updated=date(2026, 1, 1),
        )
        LawReference.objects.create(
            article_number="98",
            title="Глава 13. Проезд перекрестков",
            text="Водитель руководствуется сигналами каждого светофора.",
            source_url="https://example.test/regulated",
            last_updated=date(2026, 1, 1),
        )

        matches = rank_references(
            "Кому уступать на нерегулируемом перекрестке равнозначных дорог?",
            LawReference.objects.all(),
        )

        self.assertEqual(matches[0].reference, priority)

    def test_crossing_without_traffic_light_prefers_the_unregulated_crossing_rule(self):
        chapter = "Глава 14. Пешеходные переходы"
        regulated = LawReference.objects.create(
            article_number="108",
            title=chapter,
            text=(
                "На регулируемых пешеходных переходах при включении разрешающего сигнала "
                "светофора водитель уступает дорогу пешеходам, заканчивающим переход."
            ),
            source_url="https://example.test/regulated-crossing",
            last_updated=date(2026, 1, 1),
        )
        unregulated = LawReference.objects.create(
            article_number="106",
            title=chapter,
            text=(
                "Водитель транспортного средства уступает дорогу пешеходам, переходящим "
                "проезжую часть дороги по нерегулируемому пешеходному переходу."
            ),
            source_url="https://example.test/unregulated-crossing",
            last_updated=date(2026, 1, 1),
        )

        for question, expected in (
            ("Кому водитель уступает на переходе без светофора?", unregulated),
            ("Кого пропускают на зебре, где светофор не работает?", unregulated),
            ("Кому уступить при включении зелёного сигнала светофора?", regulated),
        ):
            with self.subTest(question=question):
                self.assertEqual(rank_references(question, LawReference.objects.all())[0].reference, expected)

