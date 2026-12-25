import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urlparse

from pdd.models import LawReference
from pdd.services.retrieval import tokenize


TRUSTED_SOURCE_HOSTS = {"adilet.zan.kz", "old.adilet.zan.kz", "www.adilet.zan.kz"}

# The corpus mixes digits and inflected numerals, e.g. «ста пятидесяти метров».
_NUMERALS = {
    word: value
    for value, forms in (
        (1, "один одна одну одного одной"), (2, "два две двух"), (3, "три трех"),
        (4, "четыре четырех"), (5, "пять пяти"), (6, "шесть шести"), (7, "семь семи"),
        (8, "восемь восьми"), (9, "девять девяти"), (10, "десять десяти"),
        (11, "одиннадцать одиннадцати"), (12, "двенадцать двенадцати"),
        (13, "тринадцать тринадцати"), (14, "четырнадцать четырнадцати"),
        (15, "пятнадцать пятнадцати"), (16, "шестнадцать шестнадцати"),
        (17, "семнадцать семнадцати"), (18, "восемнадцать восемнадцати"),
        (19, "девятнадцать девятнадцати"), (20, "двадцать двадцати"),
        (30, "тридцать тридцати"), (40, "сорок сорока"), (50, "пятьдесят пятидесяти"),
        (60, "шестьдесят шестидесяти"), (70, "семьдесят семидесяти"),
        (80, "восемьдесят восьмидесяти"), (90, "девяносто девяноста"), (100, "сто ста"),
        (200, "двести двухсот"), (300, "триста трехсот"), (400, "четыреста четырехсот"),
        (500, "пятьсот пятисот"), (1000, "тысяча тысячу тысяч тысячи"),
        (Decimal("1.5"), "полтора полторы полутора"),
    )
    for word in forms.split()
}
_WORD = "(?:" + "|".join(_NUMERALS) + ")"
_NUMBER = rf"(?:\d+(?:[.,]\d+)?|{_WORD}(?:\s+{_WORD}){{0,4}})"
_UNITS = {
    "speed": r"(?:км|километр\w*)\s*(?:/|в)\s*ч(?:ас)?",
    "volume": r"(?:кубическ\w+\s+сантиметр\w*|см[³3])",
    "cm": r"см|сантиметр\w*",
    "km": r"км|километр\w*",
    "m": r"м|метр(?:а|ов|ах|е|ы)?",
    "kg": r"кг|килограмм\w*",
    "tonne": r"т|тонн\w*",
    "minute": r"мин|минут\w*",
    "second": r"сек|секунд\w*",
    "year": r"лет(?:н\w*)?|год(?:а|ов)?",
}
_UNIT_PATTERN = "|".join(f"(?P<{name}>{pattern})" for name, pattern in _UNITS.items())
# Requiring a unit keeps sign codes, article numbers and enumerated lists out of the limits.
_MEASUREMENT = re.compile(
    rf"(?<!\w)(?<!\d[.,])(?P<start>{_NUMBER})"
    rf"(?:\s*(?:[-–—]|до)\s*(?P<end>{_NUMBER}))?\s*(?:{_UNIT_PATTERN})(?!\w)"
)
_SCALES = {"cm": ("m", Decimal("0.01")), "km": ("m", 1000), "tonne": ("kg", 1000)}
_CASE_ENDING = re.compile(r"(?<=\w{3})(?:ых|их|ой|ая|ах|ях|е|у|а|ы|и)$")


def _number(text: str) -> Decimal:
    if text[0].isdigit():
        return Decimal(text.replace(",", "."))
    total = Decimal(0)
    for word in text.split():
        value = _NUMERALS[word]
        if value == 1000:
            total = (total or 1) * value
        else:
            total += value
    return total


def _evidence(text: str) -> tuple[set[str], list[tuple[str, Decimal]]]:
    quantities = []

    def collect(match: re.Match) -> str:
        unit, factor = _SCALES.get(match.lastgroup, (match.lastgroup, 1))
        for value in (match["start"], match["end"]):
            if value:
                quantities.append((unit, _number(value) * factor))
        return " "

    normalized = text.casefold().replace("ё", "е")
    normalized = re.sub(r"(?<=\d)\s+(?=\d{3}\b)", "", normalized)
    words = tokenize(_MEASUREMENT.sub(collect, normalized))
    return {_CASE_ENDING.sub("", word) for word in words}, quantities


@dataclass(frozen=True)
class GuardrailResult:
    decision: str
    risk_score: float
    reasons: tuple[str, ...]


class GroundingGuardrail:
    """Block answers that cannot be traced to a trusted official clause."""

    def __init__(self, threshold: float = 0.25):
        self.threshold = threshold

    def evaluate(
        self,
        answer: str,
        reference: LawReference | Sequence[LawReference] | None,
        *,
        supporting_reference: LawReference | None = None,
    ) -> GuardrailResult:
        reasons: list[str] = []
        if reference is None:
            return GuardrailResult("block", 1.0, ("missing_reference",))

        references = (
            list(reference)
            if isinstance(reference, Sequence) and not isinstance(reference, LawReference)
            else [reference]
        )
        if not references or (supporting_reference is not None and supporting_reference not in references):
            return GuardrailResult("block", 1.0, ("missing_reference",))
        source_hosts = {
            (urlparse(item.source_url).hostname or "").lower() for item in references
        }
        if any(host not in TRUSTED_SOURCE_HOSTS for host in source_hosts):
            reasons.append("untrusted_source")

        answer_tokens, quantities = _evidence(answer)
        source_tokens = set()
        source_quantities = set()
        supporting_quantities = set()
        for item in references:
            words, measurements = _evidence(item.text)
            source_tokens.update(words)
            source_quantities.update(measurements)
            if item == supporting_reference:
                supporting_quantities.update(measurements)

        # The first limit must come from the cited clause. Comparisons can use other clauses too.
        if set(quantities) - source_quantities or (
            quantities and supporting_quantities and quantities[0] not in supporting_quantities
        ):
            reasons.append("unsupported_quantity")

        # Each verified quantity accounts for both the numeral and its unit.
        evidence_size = len(answer_tokens) + 2 * len(set(quantities))
        unsupported_ratio = len(answer_tokens - source_tokens) / max(evidence_size, 1)
        if unsupported_ratio > self.threshold:
            reasons.append("answer_not_grounded")

        risk_score = 1.0 if "unsupported_quantity" in reasons or "untrusted_source" in reasons else unsupported_ratio
        return GuardrailResult("block" if reasons else "allow", risk_score, tuple(reasons))
