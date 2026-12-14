import json
import re
from functools import lru_cache
from pathlib import PurePosixPath

from django.conf import settings
from django.db.models import Min

from pdd.models import LawReference


ADILET_URL = "https://old.adilet.zan.kz/rus/docs/V2300033003"
SIGN_CATEGORIES = (
    "Предупреждающие знаки",
    "Знаки приоритета",
    "Запрещающие знаки",
    "Предписывающие знаки",
    "Информационно-указательные знаки",
    "Знаки сервиса",
    "Знаки дополнительной информации (таблички)",
)
SIGN_SECTIONS = {
    f"Глава {number}. {category}": category
    for number, category in enumerate(SIGN_CATEGORIES, start=1)
}
SIGN_CODE = r"[1-7]\.\d{1,2}(?:\.\d{1,2})?[а-я]?"
SIGN_NUMBERS = rf"{SIGN_CODE}(?:\s*(?:[-–—,]|\bи\b)\s*{SIGN_CODE})*"
SIGN_DEFINITION = re.compile(
    rf'^(?:Табличка\s+)?({SIGN_NUMBERS})\.?\s*[«"](.+?)["»](?=\s*(?:[.,]|$))',
    re.IGNORECASE,
)
SIGN_OPEN_LABEL = re.compile(rf'^({SIGN_NUMBERS})(?:\.\s+|\s*[«"])([^."»]+)', re.IGNORECASE)
SIGN_CODE_RE = re.compile(rf"(?<![\w.]){SIGN_CODE}(?!\w|\.\d)", re.IGNORECASE)
SIGN_LOOKUP = re.compile(
    rf"(?:(?:что (?:такое|значит|означает)|как называется)\s+)?"
    rf"(?:дорожный\s+)?(?:знак|табличка)\s*№?\s*{SIGN_CODE}[?.!]*",
    re.IGNORECASE,
)

FEATURED_QUESTIONS = (
    ("Что означает знак 2.5?", "z611"),
    ("Что означает красный сигнал светофора?", "z192"),
    ("Нужно ли уступать пешеходу на нерегулируемом переходе?", "z376"),
    ("Что означает знак «Уступите дорогу»?", "z610"),
    ("На каком расстоянии выставляют знак аварийной остановки?", "z250"),
    ("Можно ли въезжать на пешеходный переход, если за ним затор?", "z379"),
    ("Какая скорость разрешена в жилой зоне?", "z298-p3"),
)


def public_references(language="ru"):
    return LawReference.objects.filter(is_active=True, language=language).order_by("source_order", "pk")


def material_titles(language="ru"):
    return list(public_references(language).exclude(title="").order_by().values("title").annotate(
        first_position=Min("source_order"), first_reference=Min("pk"),
    ).order_by("first_position", "first_reference").values_list("title", flat=True))


def study_context(language="ru"):
    titles = material_titles(language)
    if not titles:
        return ""
    chapters = [
        title for title in titles if title.startswith("Глава ")
        and title not in SIGN_SECTIONS and "разметка" not in title.casefold()
    ]
    supplements = [title for title in titles if title not in chapters]
    return "\n".join((
        "Документ — Правила дорожного движения Республики Казахстан (ПДД).",
        f"Число глав в основной части — {len(chapters)}.",
        *chapters,
        "В приложениях справочника доступны дорожные знаки и разметка.",
        *supplements,
        "На сайте можно читать главы и описания разметки, находить изображения знаков по номеру и разбирать примеры в чате.",
    ))


def parse_signs(reference):
    if reference.title not in SIGN_SECTIONS:
        return []
    text = re.sub(r'(?<=\d)\s+([а-я])(?=\s*[«"])', r"\1", reference.text, flags=re.IGNORECASE)
    headings = []
    while match := (SIGN_DEFINITION.match(text) or SIGN_OPEN_LABEL.match(text)):
        numbers, name = match.groups()
        if match.re is SIGN_OPEN_LABEL:
            name = re.sub(r"(?<=[а-я])\d+$", "", name.strip(), flags=re.IGNORECASE)
        if name.count('"') % 2:
            name += '"'
        headings.append((numbers, name.strip()))
        remaining = text[match.end():].lstrip()
        text = remaining.lstrip("., ")
        if not remaining.startswith(","):
            break
    return [(numbers, name, text) for numbers, name in headings]


def sign_codes(numbers: str) -> set[str]:
    codes = set(SIGN_CODE_RE.findall(numbers.lower()))
    for first, last in re.findall(rf"({SIGN_CODE})\s*[-–—]\s*({SIGN_CODE})", numbers):
        prefix, _, from_number = first.rpartition(".")
        last_prefix, _, to_number = last.rpartition(".")
        if prefix == last_prefix and from_number.isdecimal() and to_number.isdecimal():
            codes.update(f"{prefix}.{number}" for number in range(int(from_number), int(to_number) + 1))
        elif first[:-1] == last[:-1] and first[-1].isalpha() and last[-1].isalpha():
            codes.update(f"{first[:-1]}{chr(suffix)}" for suffix in range(ord(first[-1]), ord(last[-1]) + 1))
    return codes


@lru_cache(maxsize=1)
def sign_images():
    path = settings.BASE_DIR.parent / "data" / "pdd_sign_images.json"
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def sign_catalog():
    images = sign_images()
    references = public_references().filter(title__in=SIGN_SECTIONS).defer("embedding")
    for reference in references:
        for numbers, name, description in parse_signs(reference):
            codes = sorted(sign_codes(numbers), key=lambda code: tuple(
                (int(number), suffix) for number, suffix in re.findall(r"(\d+)([а-я]?)", code)
            ))
            yield {
                "numbers": numbers,
                "codes": codes,
                "name": name,
                "description": description,
                "category": SIGN_SECTIONS[reference.title],
                "section": reference.title,
                "paragraph": reference.paragraph,
                "source_url": reference.source_url,
                "images": [
                    {"code": code, "url": f"/sign-images/{PurePosixPath(images[code]).name}"}
                    for code in codes if code in images
                ],
            }
