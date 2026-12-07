import re
from collections import Counter
from dataclasses import dataclass
from math import log, sqrt
from typing import Iterable, Sequence

from django.db import connection
from pgvector.django import CosineDistance

from pdd.models import LawReference


TOKEN_RE = re.compile(r"[\w-]+", re.UNICODE)
PRIMARY_CLAUSE_RE = re.compile(r"^\s*\d{1,3}(?:-\d+)?\.\s+")
OUT_OF_SCOPE_PATTERNS = (
    re.compile(r"\bкакой\s+штраф\b", re.IGNORECASE),
    re.compile(r"\bсколько\b.*\bштраф", re.IGNORECASE),
    re.compile(r"\bкак\s+(?:быстрее\s+)?получить\b.*\bудостоверен", re.IGNORECASE),
    re.compile(r"\bстоимост\w*\b.*\bэкзамен", re.IGNORECASE),
    re.compile(r"^\s*(?:привет|здравствуй(?:те)?|добрый\s+(?:день|вечер|утро))[!.?\s]*$", re.IGNORECASE),
    re.compile(r"^\s*(?:спасибо|благодарю|пока|до\s+свидания)[!.?\s]*$", re.IGNORECASE),
    re.compile(r"^\s*(?:кто\s+ты|что\s+ты\s+умеешь|расскажи\s+(?:анекдот|шутку))[!.?\s]*$", re.IGNORECASE),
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
    (re.compile(r"жилой зон|жилая зон", re.IGNORECASE), "Глава 17."),
    (re.compile(r"развор|перестро|задн\w* ход|сигнал поворот|маневр", re.IGNORECASE), "Глава 8."),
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
        re.compile(r"(?:где|мест).*запрещ.*останов|останов.*(?:возле|у|рядом).*перекр", re.IGNORECASE),
        re.compile(r"остановка\s+запрещается|ближе\s+тридцати\s+метров|на\s+пересечении\s+проезжих", re.IGNORECASE),
        0.22,
    ),
    (
        re.compile(r"пешеход\w*\s+переход|перед\s+переход", re.IGNORECASE),
        re.compile(r"пешеход\w*\s+переход|уступает\s+дорогу\s+пешеход", re.IGNORECASE),
        0.18,
    ),
)
STOP_WORDS = {
    "как", "что", "где", "кто", "когда", "какой", "какая", "какие", "это", "или",
    "при", "для", "если", "мне", "надо", "можно",
    "нужно", "должен", "должна", "дороге", "дорога", "правило", "правила", "пдд",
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


def rank_references(question: str, references: Iterable[LawReference]) -> list[RetrievalMatch]:
    """Rank references with a transparent token-overlap baseline.

    This baseline is intentionally simple and deterministic. It gives the AI/ML
    owner a measurable point of comparison before embeddings or reranking are added.
    """
    if any(pattern.search(question) for pattern in OUT_OF_SCOPE_PATTERNS):
        return []

    question_tokens = tokenize(question)
    if not question_tokens:
        return []

    reference_list = list(references)
    chapter_hint = next((chapter for pattern, chapter in CHAPTER_HINTS if pattern.search(question)), None)
    if chapter_hint:
        hinted = [reference for reference in reference_list if chapter_hint in reference.title]
        if hinted:
            reference_list = hinted

    prepared = []
    document_frequency: Counter[str] = Counter()
    for reference in reference_list:
        title_tokens = tokenize(reference.title)
        document_tokens = tokenize(reference.text)
        prepared.append((reference, title_tokens, document_tokens))
        document_frequency.update(title_tokens | document_tokens)

    corpus_size = max(len(prepared), 1)
    weights = {
        token: log((corpus_size + 1) / (document_frequency[token] + 1)) + 1
        for token in question_tokens
    }
    total_weight = sum(weights.values()) or 1

    matches: list[RetrievalMatch] = []
    for reference, title_tokens, document_tokens in prepared:
        overlap = question_tokens & document_tokens
        title_overlap = question_tokens & title_tokens
        if not overlap and not title_overlap:
            continue
        body_recall = sum(weights[token] for token in overlap) / total_weight
        title_recall = sum(weights[token] for token in title_overlap) / total_weight
        score = body_recall + title_recall * 0.22
        if chapter_hint:
            score += 0.22
        score += _intent_boost(question, reference)
        if PRIMARY_CLAUSE_RE.match(reference.text):
            score += 0.035
        score = min(1.0, score)
        matches.append(RetrievalMatch(reference=reference, score=score))

    return sorted(matches, key=lambda match: (-match.score, match.reference.pk))


def hybrid_rank_references(
    question: str,
    references: Iterable[LawReference],
    query_embedding: Sequence[float] | None,
    candidate_limit: int = 24,
) -> list[RetrievalMatch]:
    """Fuse lexical and vector candidates, then rerank without another LLM call."""
    reference_list = list(references)
    lexical = rank_references(question, reference_list)
    if query_embedding is None:
        return [
            RetrievalMatch(item.reference, item.score, lexical_score=item.score)
            for item in lexical
        ]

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
        lexical_score = lexical_by_id.get(reference_id, RetrievalMatch(reference, 0)).score
        semantic_score = semantic_by_id.get(reference_id, RetrievalMatch(reference, 0)).score
        lexical_rrf = (
            61 / (60 + lexical_rank[reference_id]) if reference_id in lexical_rank else 0
        )
        semantic_rrf = (
            61 / (60 + semantic_rank[reference_id]) if reference_id in semantic_rank else 0
        )
        reciprocal_rank_score = (lexical_rrf + semantic_rrf) / 2
        score = min(
            1.0,
            semantic_score * 0.54
            + lexical_score * 0.32
            + reciprocal_rank_score * 0.08
            + _intent_boost(question, reference),
        )
        reranked.append(
            RetrievalMatch(
                reference=reference,
                score=score,
                lexical_score=lexical_score,
                semantic_score=semantic_score,
            )
        )
    return sorted(reranked, key=lambda item: (-item.score, item.reference.pk))


def is_out_of_scope(question: str) -> bool:
    return any(pattern.search(question) for pattern in OUT_OF_SCOPE_PATTERNS)


def _intent_boost(question: str, reference: LawReference) -> float:
    searchable = f"{reference.title} {reference.text}"
    return sum(
        boost
        for question_pattern, source_pattern, boost in INTENT_BOOSTS
        if question_pattern.search(question) and source_pattern.search(searchable)
    )


def _semantic_matches(
    references: list[LawReference],
    query_embedding: Sequence[float],
    limit: int,
) -> list[RetrievalMatch]:
    embedded = [
        reference
        for reference in references
        if reference.embedding is not None
        and reference.embedded_source_hash == reference.source_hash
    ]
    if not embedded:
        return []
    if connection.vendor == "postgresql":
        ids = [reference.pk for reference in embedded]
        queryset = (
            LawReference.objects.filter(pk__in=ids)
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

    matches = [
        RetrievalMatch(
            reference=reference,
            score=_cosine_similarity(reference.embedding, query_embedding),
            semantic_score=_cosine_similarity(reference.embedding, query_embedding),
        )
        for reference in embedded
    ]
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

