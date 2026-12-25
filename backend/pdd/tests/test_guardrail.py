from django.test import SimpleTestCase

from pdd.models import LawReference
from pdd.services.guardrail import GroundingGuardrail


def clause(text, host="old.adilet.zan.kz"):
    return LawReference(text=text, source_url=f"https://{host}/rus/docs/V2300033003")


class GroundingGuardrailTests(SimpleTestCase):
    def setUp(self):
        self.guardrail = GroundingGuardrail(threshold=0.42)
        self.residential = clause(
            "3) транспортных средств в жилых зонах и на дворовых территориях "
            "со скоростью не более 20 км/ч."
        )

    def test_accepts_conversational_phrasing_and_equivalent_units(self):
        result = self.guardrail.evaluate("В жилой зоне можно ехать 20 км/ч.", self.residential)
        self.assertEqual(result.decision, "allow")
        for original, equivalent in (
            ("пятнадцати метров", "15 м"),
            ("ста пятидесяти метров", "150 м"),
            ("четырех-шести метров", "от 4 до 6 м"),
            ("двадцати пяти километров в час", "25 км/час"),
            ("шестнадцатилетнего возраста", "16 лет"),
            ("трёх тысяч пятьсот килограмм", "3,5 т"),
            ("сорок сантиметров", "0.4 м"),
            ("пять минут", "5 мин"),
        ):
            with self.subTest(original=original):
                self.assertEqual(self.guardrail.evaluate(equivalent, clause(original)).decision, "allow")

    def test_blocks_substituted_numbers_units_and_range_endpoints(self):
        for source, replacement in (
            ("20 км/ч", "80 км/ч"),
            ("20 км/ч", "двадцать метров"),
            ("20 км/ч", "восемьдесят километров в час"),
            ("четырёх-шести метров", "4–7 м"),
            ("3,5 т", "3,5 кг"),
            ("от 4 до 6 метров", "3–6 метров"),
        ):
            with self.subTest(replacement=replacement):
                result = self.guardrail.evaluate(replacement, clause(source))
                self.assertEqual(result.decision, "block")
                self.assertIn("unsupported_quantity", result.reasons)

    def test_article_and_sign_numbers_do_not_supply_a_limit(self):
        source = clause('80. Знак 3.20 "Обгон запрещен".')
        self.assertEqual(self.guardrail.evaluate(source.text, source).decision, "allow")
        for unsupported in ("80 км/ч", "20 км/ч", "3.20 м"):
            with self.subTest(unsupported=unsupported):
                self.assertIn("unsupported_quantity", self.guardrail.evaluate(unsupported, source).reasons)

    def test_similar_clauses_cannot_supply_a_different_main_limit(self):
        other = clause("На других дорогах разрешено движение со скоростью не более 80 км/ч.")
        refs = [other, self.residential]
        result = self.guardrail.evaluate(
            "В жилых зонах и на дворовых территориях не более 80 км/ч.",
            refs,
            supporting_reference=self.residential,
        )
        self.assertIn("unsupported_quantity", result.reasons)
        comparison = self.guardrail.evaluate(
            "В жилых зонах — 20 км/ч, на других дорогах — 80 км/ч.",
            refs,
            supporting_reference=self.residential,
        )
        self.assertEqual(comparison.decision, "allow")

    def test_supporting_clause_must_be_present_and_all_hosts_trusted(self):
        other = clause("20 км/ч", "bad.example")
        missing = self.guardrail.evaluate("20 км/ч", [self.residential], supporting_reference=other)
        self.assertIn("missing_reference", missing.reasons)
        untrusted = self.guardrail.evaluate(
            "20 км/ч", [self.residential, other], supporting_reference=self.residential,
        )
        self.assertIn("untrusted_source", untrusted.reasons)
