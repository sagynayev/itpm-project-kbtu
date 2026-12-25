from django.test import SimpleTestCase

from pdd.management.commands.sync_adilet import AdiletRulesParser


SAMPLE = """
<h3 id="a">Правила дорожного движения</h3>
<h3 id="b">Глава 13. Проезд перекрестков</h3>
<p id="z100">100. Первый официальный пункт.</p>
<span class="note">Сноска от 03.11.2026.</span>
<p id="z101">1) вложенное условие;</p>
<h3>Основные положения по допуску транспортных средств к эксплуатации</h3>
<p id="z999">Этот текст не относится к ПДД.</p>
"""


class AdiletRulesParserTests(SimpleTestCase):
    def test_hyphenated_point_keeps_its_own_subpoints(self):
        parser = AdiletRulesParser()
        parser.feed("""
            <h3>Правила дорожного движения</h3>
            <h3>Глава 24. Дополнительные требования</h3>
            <p id="z516">166. Первый пункт.</p>
            <p id="z1097">168-1. Водители электрических самокатов двигаются по:</p>
            <p>1) обочине;</p>
            <p id="z522">169. Следующий пункт.</p>
        """)
        self.assertEqual([row["article_number"] for row in parser.rows], ["166", "168-1", "168-1", "169"])

    def test_extracts_only_pdd_section_and_keeps_parent_point(self):
        parser = AdiletRulesParser()
        parser.feed(SAMPLE)

        self.assertEqual(len(parser.rows), 2)
        self.assertEqual(parser.rows[0]["article_number"], "100")
        self.assertEqual(parser.rows[1]["article_number"], "100")
        self.assertEqual(parser.rows[1]["paragraph"], "z101")
        self.assertEqual(parser.effective_date().isoformat(), "2026-11-03")

    def test_retains_clauses_without_anchors_and_links_to_official_parent(self):
        parser = AdiletRulesParser()
        parser.feed("""
            <h3>Правила дорожного движения</h3>
            <h3 id="z296">Глава 10. Скорость движения</h3>
            <p id="z298">73. В населенных пунктах разрешается движение:</p>
            <p>1) транспортных средств со скоростью не более 60 км/ч;</p>
            <p class="note">Сноска.</p>
            <h3 id="z679">Глава 5. Информационно-указательные знаки</h3>
            <p>5.16.3 "Диагональный пешеходный переход".</p>
            <h3 id="z837">Рис. 2. ДОРОЖНЫЕ ЗНАКИ</h3>
            <p><table><tr><td><p>Подпись изображения</p></td></tr></table></p>
        """)
        self.assertEqual([row["paragraph"] for row in parser.rows], ["z298", "z298-p1", "sign-5.16.3"])
        self.assertTrue(parser.rows[1]["source_url"].endswith("#z298"))
        self.assertTrue(parser.rows[2]["source_url"].endswith("#z679"))
