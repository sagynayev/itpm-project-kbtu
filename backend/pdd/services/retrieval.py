import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from math import log, sqrt
from typing import Iterable, Sequence

from django.conf import settings
from django.db import connection
from django.db.models import F
from pgvector.django import CosineDistance

from pdd.models import LawReference
from pdd.services.chunks import parent_contexts
from pdd.services.learning_materials import (
    SIGN_CODE_RE,
    SIGN_LOOKUP,
    SIGN_SECTIONS,
    parse_signs,
    sign_codes,
)


TOKEN_RE = re.compile(r"[\w-]+", re.UNICODE)
PRIMARY_CLAUSE_RE = re.compile(r"^\s*(\d{1,3}(?:-\d+)?)\.\s+")
SUBCLAUSE_RE = re.compile(r"^\s*(\d{1,3}(?:-\d+)?)\)\s+")
CLAUSE_REQUEST = re.compile(
    r"\b(?:пункт(?:а|е|у|ом)?|п\.)\s*№?\s*(\d{1,3}(?:-\d+)?)\b(?!\.\d)", re.IGNORECASE
)
SUBCLAUSE_REQUEST = re.compile(r"\b(?:подпункт(?:а|е|у|ом)?|пп\.)\s*№?\s*(\d{1,3}(?:-\d+)?)\b", re.IGNORECASE)
OUT_OF_SCOPE_PATTERNS = (
    re.compile(r"\b(?:bfs|dfs|бфс|дфс|поиск\w*\s+в\s+(?:ширину|глубину))\b", re.IGNORECASE),
    re.compile(r"\bкакой\s+штраф\b", re.IGNORECASE),
    re.compile(r"\bсколько\b.*\bштраф", re.IGNORECASE),
    re.compile(r"\bкак\s+(?:быстрее\s+)?получить\b.*\bудостоверен", re.IGNORECASE),
    re.compile(r"\bстоимост\w*\b.*\bэкзамен", re.IGNORECASE),
    re.compile(r"\b(?:срок\s+действия|замен\w*|продл\w*)\s+(?:водительск\w*\s+)?(?:прав\b|удостоверен\w*)", re.IGNORECASE),
    re.compile(r"^\s*(?:кто(?:\s+сейчас)?|как\s+зовут)\s+(?:является\s+)?(?:президент|премьер-министр)\w*\b", re.IGNORECASE),
    re.compile(
        r"^\s*(?:(?:как|где|у кого)\s+)?(?:мне\s+)?(?:купить|продать)\b.*"
        r"\b(?:автомобил|машин|мотоцикл)\w*\b",
        re.IGNORECASE,
    ),
    re.compile(r"^\s*расскажи\s+(?:анекдот|шутку)[!.?\s]*$", re.IGNORECASE),
)
SIGN_WORD = re.compile(r"\b(?:знак\w*|табличк\w*)\b", re.IGNORECASE)
DEFINITION_INTENT = re.compile(r"\b(?:в чем разница|чем отлича\w*|что (?:такое|означает|значит)|разница между)\b", re.IGNORECASE)
DEFINITION_TEXT = re.compile(r"^\d{1,2}\)\s*(.*?)\s+[-–—]\s*")
INACTIVE_TRAFFIC_LIGHT = (
    r"(?:без\s+светофор\w*|с\s+(?:неработающ|выключенн)\w*\s+светофор\w*|"
    r"(?:где\s+)?(?:светофор\w*\s+не\s+работает|не\s+работает\s+светофор\w*))"
)
SEARCH_ALIASES = (
    (
        re.compile(rf"\b(?:(?:пешеходн\w*\s+)?переход\w*|зебр\w*)[,\s]+{INACTIVE_TRAFFIC_LIGHT}\b", re.IGNORECASE),
        "нерегулируемый пешеходный переход",
    ),
    (
        re.compile(rf"\bперекр[её]ст\w*[,\s]+{INACTIVE_TRAFFIC_LIGHT}\b", re.IGNORECASE),
        "нерегулируемый перекресток",
    ),
    (re.compile(r"\b(?:разворачив|разверну)\w*\b", re.IGNORECASE), "разворот"),
    (re.compile(r"\b(?:ж\s*[/.-]?\s*д)\b", re.IGNORECASE), "железнодорожный"),
    (re.compile(r"\bза\s+городом\b", re.IGNORECASE), "вне населенного пункта"),
    (re.compile(r"\bв\s+городе\b", re.IGNORECASE), "в населенном пункте"),
    (re.compile(r"\b(?:во?\s+двор(?:е|ах)|на\s+дворов\w+\s+территори\w+)\b", re.IGNORECASE), "на дворовой территории"),
    (re.compile(r"\bза\s+рул[её]м\b", re.IGNORECASE), "при управлении транспортным средством"),
    (re.compile(r"\bсда\w*\s+назад\b", re.IGNORECASE), "движение задним ходом"),
    (re.compile(r"\b(?:километр\w*\s+в\s+час|км/ч(?:ас)?)\b", re.IGNORECASE), "скорость"),
    (re.compile(r"\bсколько\s+(?:можно\s+)?(?:ехать|ездить)\b", re.IGNORECASE), "скорость"),
)
# Convert everyday terms into the vocabulary used in the rulebook before both
# lexical retrieval and embedding. The original question still goes to the model.
ROAD_TERMS = {
    "аварийк": "аварийная световая сигнализация",
    "автокресл": "детское удерживающее устройство",
    "гололед": "гололедица",
    "дтп": "дорожно-транспортное происшествие",
    "зебр": "пешеходный переход",
    "кирпич": "въезд запрещен",
    "мигалк": "проблесковый маячок",
    "мобильник": "телефон",
    "пробк": "затор",
    "сирен": "специальный звуковой сигнал",
    "смартфон": "телефон",
    "парковаться": "стоянка",
    "трос": "гибкая сцепка",
    "электросамокат": "электрический самокат",
}
ROAD_TERM_RE = re.compile(
    r"\b(" + "|".join(ROAD_TERMS) + r")(?:а|е|и|у|ы|ой|ом|ах|ов|ами|ам|ою)?\b",
    re.IGNORECASE,
)
CHAPTER_HINTS = (
    (
        re.compile(
            r"светофор|стоп[- ]?лини|(?:красн|зел[её]н|желт)\w*\s+сигнал|"
            r"(?:на|при)\s+красн\w*|дополнительн\w*\s+секц|зел[её]н\w*\s+стрелк",
            re.IGNORECASE,
        ),
        "Глава 5.",
    ),
    (re.compile(r"аварийн", re.IGNORECASE), "Глава 7."),
    (re.compile(r"автобус|маршрутн", re.IGNORECASE), "Глава 18."),
    (re.compile(r"обгон", re.IGNORECASE), "Глава 11."),
    (re.compile(r"железнодорож|переезд", re.IGNORECASE), "Глава 15."),
    (
        re.compile(r"парков|стоянк|останов(?:к|ит|лен|иться|иться|ка)", re.IGNORECASE),
        "Глава 12.",
    ),
    (re.compile(r"автомагистрал", re.IGNORECASE), "Глава 16."),
    (re.compile(r"скорост\w*.*(?:жил\w* зон\w*|дворов)", re.IGNORECASE), "Глава 10."),
    (re.compile(r"жилой зон|жилая зон", re.IGNORECASE), "Глава 17."),
    (re.compile(r"развор|разворач|перестро|задн\w* ход|сигнал поворот|поворотник|маневр", re.IGNORECASE), "Глава 8."),
    (re.compile(r"пешеход|бел\w* трост", re.IGNORECASE), "Глава 14."),
    (re.compile(r"перекр[её]ст", re.IGNORECASE), "Глава 13."),
    (re.compile(r"полос|расположен\w* транспорт", re.IGNORECASE), "Глава 9."),
    (re.compile(r"скорост", re.IGNORECASE), "Глава 10."),
    (re.compile(r"ближн\w* свет|дальн\w* свет|светов\w* прибор", re.IGNORECASE), "Глава 19."),
    (re.compile(r"буксир", re.IGNORECASE), "Глава 20."),
    (re.compile(r"обуч\w* вожден|учебн\w* езд", re.IGNORECASE), "Глава 21."),
    (re.compile(r"пассажир|реб[её]н|удерживающ", re.IGNORECASE), "Глава 22."),
    (re.compile(r"груз", re.IGNORECASE), "Глава 23."),
    (re.compile(r"самокат|велосипед|гужев", re.IGNORECASE), "Глава 24."),
    (re.compile(r"опорно-двигатель|инвалидн\w* коляск", re.IGNORECASE), "Глава 25."),
    (re.compile(r"колонн.*видимост|видимост.*колонн", re.IGNORECASE), "Глава 26."),
    (re.compile(r"беспилот", re.IGNORECASE), "Глава 27."),
)

INTENT_BOOSTS = (
    (
        re.compile(
            r"(?=.*(?:красн\w*|ж[её]лт\w*))(?=.*(?:зел[её]н\w*\s+стрелк|дополнительн\w+\s+секци))",
            re.IGNORECASE,
        ),
        re.compile(
            r"в направлении стрелки, включенной в дополнительной секции одновременно с желтым или красным", re.IGNORECASE
        ),
        0.74,
    ),
    (
        re.compile(r"(?:на|при)\s+красн\w*|красн\w*\s+сигнал", re.IGNORECASE),
        re.compile(r"красн\w*\s+сигнал.*запрещ|зел[её]н\w*\s+стрелк.*дополнительн", re.IGNORECASE),
        0.24,
    ),
    (
        re.compile(r"нерегулируем\w*\s+перекр|перекр.*(?:равнознач|главн|второстеп)", re.IGNORECASE),
        re.compile(r"перекрестке\s+(?:неравнозначных|равнозначных)|главной\s+дорог|приближающимся\s+справа", re.IGNORECASE),
        0.22,
    ),
    (
        re.compile(r"(?:где|мест).*запрещ.*останов|(?:стоянк|останов).*(?:возле|у|рядом).*перекр", re.IGNORECASE),
        re.compile(r"остановка\s+запрещается|ближе\s+тридцати\s+метров|на\s+пересечении\s+проезжих", re.IGNORECASE),
        0.22,
    ),
    (
        re.compile(r"пешеход\w*\s+переход|перед\s+переход", re.IGNORECASE),
        re.compile(r"пешеход\w*\s+переход|уступает\s+дорогу\s+пешеход", re.IGNORECASE),
        0.10,
    ),
    (
        re.compile(
            r"(?=.*нерегулируем\w*\s+пешеходн\w*\s+переход)(?=.*(?:уступ|пропу(?:ск|ст)|приоритет))",
            re.IGNORECASE,
        ),
        re.compile(r"уступает дорогу пешеходам.*по нерегулируемому пешеходному переходу", re.IGNORECASE),
        0.26,
    ),
    (
        re.compile(r"(?:развор|разворач).*пешеход", re.IGNORECASE),
        re.compile(r"на пешеходных переходах и перекрестках по линии тротуаров", re.IGNORECASE),
        0.38,
    ),
    (
        re.compile(r"обгон.*(?:железнодорож|переезд)|(?:железнодорож|переезд).*обгон", re.IGNORECASE),
        re.compile(r"на железнодорожных переездах и ближе ста метров перед ними", re.IGNORECASE),
        0.38,
    ),
    (
        re.compile(r"(?:когда|в каких случаях).*аварийн.*сигнал", re.IGNORECASE),
        re.compile(r"^\d+\. Аварийная световая сигнализация включается:", re.IGNORECASE),
        0.26,
    ),
    (
        re.compile(r"поворотник\w*|(?:сигнал\w* |указател\w* )поворот", re.IGNORECASE),
        re.compile(
            r"перед началом выполнения маневра.*подает сигналы|"
            r"подача сигнала указателями поворота.*заблаговременно",
            re.IGNORECASE,
        ),
        0.55,
    ),
    (
        re.compile(r"(?:кому|уступ\w*).*поворот.*налево", re.IGNORECASE),
        re.compile(r"при повороте налево или развороте.*уступает дорогу транспортным средствам", re.IGNORECASE),
        0.42,
    ),
    (
        re.compile(r"(?:где|перед чем).*останов\w*.*переезд", re.IGNORECASE),
        re.compile(r"водитель останавливается у стоп-линии.*у границы железнодорожного переезда", re.IGNORECASE),
        0.48,
    ),
    (
        re.compile(r"кто.*(?:приоритет|преимущест).*нерегулируем\w*\s+перекр", re.IGNORECASE),
        re.compile(r"^\d+\. На перекрестке (?:равнозначных|неравнозначных) дорог", re.IGNORECASE),
        0.36,
    ),
    (
        re.compile(r"кто.*обуч\w*.*вождени", re.IGNORECASE),
        re.compile(r"обучающий имеет при себе соответствующее квалификационное свидетельство", re.IGNORECASE),
        0.50,
    ),
    (
        re.compile(r"скорост\w*.*(?:жил\w* зон\w*|дворов)", re.IGNORECASE),
        re.compile(r"в жилых зонах и на дворовых территориях со скоростью", re.IGNORECASE),
        0.65,
    ),
)
STOP_WORDS = {
    "как", "что", "где", "кто", "когда", "какой", "какая", "какие", "это", "или",
    "при", "для", "если", "мне", "надо", "можно",
    "нужно", "должен", "должна", "дороге", "дорога", "правило", "правила", "пдд",
    "означает", "значит", "такое", "отличается", "отличаются", "между", "разница",
    "пожалуйста", "подскажи", "подскажите", "скажи", "скажите",
}
RUSSIAN_SUFFIXES = (
    "ается", "яется", "иться", "аться", "яться", "ются", "ится", "ется",
    "иями", "ями", "ами", "ого", "ему", "ому", "ими", "ыми", "ена", "ены", "ено",
    "ий", "ый", "ая",
    "яя", "ое", "ее", "ие", "ые", "ую", "юю", "ам", "ям", "ах", "ях", "ов",
    "ев", "ом", "ем", "ой", "ей", "ить", "ать", "ять", "ет", "ют", "ит", "ят",
    "ы", "и", "а", "я", "у", "ю", "е", "о",
)


def normalize_token(token: str) -> str:
    token = token.lower().replace("ё", "е")
    for suffix in RUSSIAN_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def tokenize(value: str) -> set[str]:
    return {
        normalize_token(token)
        for token in TOKEN_RE.findall(value)
        if len(token) > 2 and token.lower() not in STOP_WORDS
    }


@dataclass(frozen=True)
class RetrievalMatch:
    reference: LawReference
    score: float
    lexical_score: float = 0.0
    semantic_score: float = 0.0
    exact_identifier: bool = False


def question_sign_codes(question: str) -> set[str]:
    return set(SIGN_CODE_RE.findall(question.casefold())) if SIGN_WORD.search(question) else set()


def normalize_search_question(question: str) -> str:
    for pattern, term in SEARCH_ALIASES:
        question = pattern.sub(term, question)
    return ROAD_TERM_RE.sub(lambda match: ROAD_TERMS[match[1].casefold()], question)


@lru_cache(maxsize=1)
def _vocabulary(texts: tuple[str, ...]) -> set[str]:
    words = {word for text in texts for word in TOKEN_RE.findall(text.casefold().replace("ё", "е"))}
    words.update(ROAD_TERMS)
    words.update({"поворотник", "электросамокате", "электросамоката", "электросамокаты"})
    return words


def _correct_spelling(question: str, vocabulary: set[str]) -> str:
    """Repair a single misspelling only when the corpus yields one candidate."""
    def correct(match: re.Match) -> str:
        word = match[0].casefold().replace("ё", "е")
        if word in vocabulary or word in STOP_WORDS:
            return match[0]
        candidates = set()
        for index in range(len(word) + 1):
            before, after = word[:index], word[index:]
            if before + after[1:] in vocabulary:
                candidates.add(before + after[1:])
            if len(after) > 1:
                swapped = before + after[1] + after[0] + after[2:]
                if swapped in vocabulary:
                    candidates.add(swapped)
            for letter in "абвгдежзийклмнопрстуфхцчшщъыьэюя":
                inserted = before + letter + after
                replaced = before + letter + after[1:]
                if inserted in vocabulary:
                    candidates.add(inserted)
                if replaced in vocabulary:
                    candidates.add(replaced)
            if len(candidates) > 1:
                return match[0]
        return next(iter(candidates), match[0])

    return re.sub(r"\b[а-яё]{5,24}\b", correct, question, count=24, flags=re.IGNORECASE)


@lru_cache(maxsize=4096)
def _search_terms(text: str) -> frozenset[str]:
    # Match noun and verb forms with the same root, keeping common negative
    # prefixes (e.g. «регулируемый» / «нерегулируемый») distinct.
    terms = set()
    for word in TOKEN_RE.findall(text.casefold().replace("ё", "е")):
        if len(word) <= 2 or word in STOP_WORDS:
            continue
        token = normalize_token(word)
        # Preserve matches for short nouns such as «люк» / «люки» or «ряд» / «ряду».
        if len(word) == 4 and word[-1] in "ыиуеая":
            token = word[:-1]
        if word.startswith(("останавлив", "остановит", "остановил")):
            token = "остановк"
        elif word.startswith(("запрещ", "нельзя")):
            token = "запрещ"
        elif word.startswith(("пристег", "перестро", "обгон", "буксир", "мига", "ослеп", "уступ")):
            token = re.match(r"пристег|перестро|обгон|буксир|мига|ослеп|уступ", word)[0]
        elif word.startswith("жил") and word[3:] in {"ая", "ой", "ую", "ых", "ые", "ом"}:
            token = "жил"
        terms.add(token)
    return frozenset(terms)


def _explicit_clause_matches(question: str, references: list[LawReference]) -> list[RetrievalMatch]:
    numbers = set(CLAUSE_REQUEST.findall(question))
    if not numbers:
        return []
    subpoints = set(SUBCLAUSE_REQUEST.findall(question))
    matches = []
    for reference in references:
        primary = PRIMARY_CLAUSE_RE.match(reference.text)
        if primary and primary[1] in numbers:
            matches.append(RetrievalMatch(reference, 1.0, exact_identifier=True))
        elif subpoints and reference.article_number in numbers and reference.title not in SIGN_SECTIONS:
            subpoint = SUBCLAUSE_RE.match(reference.text)
            if subpoint and subpoint[1] in subpoints:
                matches.insert(0, RetrievalMatch(reference, 1.0, exact_identifier=True))
    return matches


def rank_references(question: str, references: Iterable[LawReference]) -> list[RetrievalMatch]:
    """Rank each passage with the headings that govern its subpoints."""
    if is_out_of_scope(question):
        return []

    reference_list = list(references)
    if clause_matches := _explicit_clause_matches(question, reference_list):
        return clause_matches
    vocabulary = _vocabulary(tuple(reference.text for reference in reference_list))
    question = normalize_search_question(_correct_spelling(question, vocabulary))
    question_tokens = _search_terms(question)
    if not question_tokens:
        return []

    chapter_hint = next((chapter for pattern, chapter in CHAPTER_HINTS if pattern.search(question)), None)
    requested_codes = question_sign_codes(question)
    definition_intent = DEFINITION_INTENT.search(question.casefold().replace("ё", "е"))
    active_boosts = [(source, boost) for pattern, source, boost in INTENT_BOOSTS if pattern.search(question)]

    prepared = []
    document_frequency: Counter[str] = Counter()
    parents = parent_contexts(reference_list)
    for reference in reference_list:
        title_tokens = _search_terms(reference.title)
        document_tokens = _search_terms(reference.text)
        document_frequency.update(title_tokens | document_tokens)
        context = frozenset().union(*(_search_terms(item.text) for item in parents.get(reference.pk, ())))
        prepared.append((reference, title_tokens, document_tokens, context))

    corpus_size = max(len(prepared), 1)
    weights = {
        token: log((corpus_size + 1) / (document_frequency[token] + 1)) + 1 if document_frequency[token] else 1.5
        for token in question_tokens
    }
    total_weight = sum(weights.values()) or 1
    rare_terms = {term for term in question_tokens if 0 < document_frequency[term] <= max(1, corpus_size // 250)}

    matches: list[tuple[bool, float, RetrievalMatch]] = []
    for reference, title_tokens, document_tokens, context in prepared:
        signs = parse_signs(reference) if requested_codes or definition_intent else []
        exact_sign = any(requested_codes & sign_codes(numbers) for numbers, _, _ in signs)
        if exact_sign:
            matches.append((True, 1.0, RetrievalMatch(reference, 1.0, exact_identifier=True)))
            continue
        overlap = question_tokens & document_tokens
        title_overlap = question_tokens & title_tokens
        intent = sum(boost for pattern, boost in active_boosts if pattern.search(reference.text))
        if requested_codes and reference.title in SIGN_SECTIONS and requested_codes & sign_codes(reference.text):
            # A sign's definition and the paragraphs specifying its scope can
            # be far apart. Range references such as 3.26–3.30 count too.
            intent += 0.68
        if not overlap and not title_overlap and intent < 0.3:
            continue
        body_recall = sum(weights[token] for token in overlap) / total_weight
        title_recall = sum(weights[token] for token in title_overlap) / total_weight
        contextual_overlap = (question_tokens & context) - overlap
        context_recall = sum(weights[token] for token in contextual_overlap) / total_weight
        score = body_recall + title_recall * 0.28 + context_recall * 0.82
        hinted_chapter = (
            chapter_hint and reference.title.startswith(chapter_hint)
            and reference.title not in SIGN_SECTIONS and "разметка" not in reference.title.lower()
        )
        if hinted_chapter:
            score += 0.37
        if definition_intent:
            if SIGN_WORD.search(question) and any(
                name.casefold().replace("ё", "е") in question.casefold().replace("ё", "е")
                for _, name, _ in signs
            ):
                score += 1.25
            elif reference.title == "Глава 1. Общие положения":
                definition = _defined_term_tokens(reference.text)
                if definition and definition <= question_tokens:
                    score += 0.85
        if rare_terms & overlap:
            score += 0.38
        score += intent
        if PRIMARY_CLAUSE_RE.match(reference.text):
            score += 0.035
        matches.append((False, score, RetrievalMatch(reference=reference, score=min(1.0, score))))

    matches.sort(key=lambda item: (not item[0], -item[1], item[2].reference.pk))
    if requested_codes and SIGN_LOOKUP.fullmatch(question):
        return [item for exact, _, item in matches if exact]
    return [item for _, _, item in matches]


def hybrid_rank_references(
    question: str,
    references: Iterable[LawReference],
    query_embedding: Sequence[float] | None,
    candidate_limit: int = 24,
) -> list[RetrievalMatch]:
    """Fuse lexical and vector candidates, then rerank without another LLM call."""
    if is_out_of_scope(question):
        return []
    reference_list = list(references)
    lexical = rank_references(question, reference_list)
    if query_embedding is None or SIGN_LOOKUP.fullmatch(question):
        return [
            RetrievalMatch(item.reference, item.score, lexical_score=item.score, exact_identifier=item.exact_identifier)
            for item in lexical
        ]

    question = normalize_search_question(question)
    semantic = _semantic_matches(reference_list, query_embedding, candidate_limit)
    lexical_candidates = lexical[:candidate_limit]
    lexical_by_id = {item.reference.pk: item for item in lexical_candidates}
    semantic_by_id = {item.reference.pk: item for item in semantic}
    lexical_rank = {item.reference.pk: rank for rank, item in enumerate(lexical_candidates, 1)}
    semantic_rank = {item.reference.pk: rank for rank, item in enumerate(semantic, 1)}
    reference_by_id = {
        item.reference.pk: item.reference for item in lexical_candidates + semantic
    }

    reranked = []
    for reference_id, reference in reference_by_id.items():
        lexical_match = lexical_by_id.get(reference_id)
        lexical_score = lexical_match.score if lexical_match else 0.0
        semantic_score = semantic_by_id.get(reference_id, RetrievalMatch(reference, 0)).score
        lexical_rrf = (
            61 / (60 + lexical_rank[reference_id]) if reference_id in lexical_rank else 0
        )
        semantic_rrf = (
            61 / (60 + semantic_rank[reference_id]) if reference_id in semantic_rank else 0
        )
        reciprocal_rank_score = (lexical_rrf + semantic_rrf) / 2
        exact_identifier = bool(lexical_match and lexical_match.exact_identifier)
        combined = (
            semantic_score * 0.54
            + lexical_score * 0.32
            + reciprocal_rank_score * 0.08
            + _intent_boost(question, reference)
        )
        # Missing from one top-k list is not evidence against a candidate.
        # Preserve strong matches, including exact terms outside the vector set.
        score = 1.0 if exact_identifier else min(1.0, max(combined, lexical_score * 0.62, semantic_score * 0.78))
        reranked.append(
            RetrievalMatch(
                reference=reference,
                score=score,
                lexical_score=lexical_score,
                semantic_score=semantic_score,
                exact_identifier=exact_identifier,
            )
        )
    return sorted(reranked, key=lambda item: (
        not item.exact_identifier, -item.score, lexical_rank.get(item.reference.pk, candidate_limit + 1), item.reference.pk
    ))


def is_out_of_scope(question: str) -> bool:
    return any(pattern.search(question) for pattern in OUT_OF_SCOPE_PATTERNS)


def _intent_boost(question: str, reference: LawReference) -> float:
    searchable = f"{reference.title} {reference.text}"
    return sum(
        boost
        for question_pattern, source_pattern, boost in INTENT_BOOSTS
        if question_pattern.search(question) and (
            source_pattern.search(reference.text) or source_pattern.search(searchable)
        )
    )


def _defined_term_tokens(text: str) -> set[str]:
    match = DEFINITION_TEXT.match(text)
    return tokenize(match[1]) if match else set()


def _semantic_matches(
    references: list[LawReference],
    query_embedding: Sequence[float],
    limit: int,
) -> list[RetrievalMatch]:
    if not references:
        return []
    if connection.vendor == "postgresql":
        queryset = (
            LawReference.objects.filter(
                pk__in=[reference.pk for reference in references],
                embedding__isnull=False,
                embedding_model=settings.OPENAI_EMBEDDING_MODEL,
                embedded_source_hash=F("source_hash"),
            ).defer("embedding")
            .annotate(distance=CosineDistance("embedding", query_embedding))
            .order_by("distance")[:limit]
        )
        return [
            RetrievalMatch(
                reference=reference,
                score=max(0.0, min(1.0, 1 - float(reference.distance))),
                semantic_score=max(0.0, min(1.0, 1 - float(reference.distance))),
            )
            for reference in queryset
        ]

    matches = []
    for reference in references:
        if (
            reference.embedding is not None
            and reference.embedding_model == settings.OPENAI_EMBEDDING_MODEL
            and reference.embedded_source_hash == reference.source_hash
        ):
            score = _cosine_similarity(reference.embedding, query_embedding)
            matches.append(RetrievalMatch(reference, score, semantic_score=score))
    return sorted(matches, key=lambda item: (-item.score, item.reference.pk))[:limit]


def _cosine_similarity(first: Sequence[float], second: Sequence[float]) -> float:
    left = [float(value) for value in first]
    right = [float(value) for value in second]
    if len(left) != len(right) or not left:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    denominator = sqrt(sum(value * value for value in left)) * sqrt(
        sum(value * value for value in right)
    )
    return dot / denominator if denominator else 0.0

