from collections.abc import Mapping, Sequence

from django.conf import settings
from openai import OpenAI

from pdd.models import LawReference
from pdd.services.chunks import parent_contexts


class OpenAIEmbeddingService:
    """Small, batch-friendly wrapper around the OpenAI embeddings endpoint."""

    def __init__(self, client=None):
        self.client = client or OpenAI(
            api_key=settings.OPENAI_API_KEY,
            timeout=settings.OPENAI_TIMEOUT_SECONDS,
            max_retries=0,
        )

    def embed_query(self, question: str) -> list[float]:
        return self.embed_many([query_embedding_text(question)])[0]

    def embed_references(
        self,
        references: Sequence[LawReference],
        contexts: Mapping[int, Sequence[LawReference]] | None = None,
    ) -> list[list[float]]:
        if contexts is None:
            contexts = parent_contexts(references)
        return self.embed_many([
            reference_embedding_text(item, contexts.get(item.pk, ())) for item in references
        ])

    def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self.client.embeddings.create(
            model=settings.OPENAI_EMBEDDING_MODEL,
            input=list(texts),
            dimensions=settings.OPENAI_EMBEDDING_DIMENSIONS,
            encoding_format="float",
        )
        ordered = sorted(response.data, key=lambda item: item.index)
        vectors = [list(item.embedding) for item in ordered]
        if len(vectors) != len(texts):
            raise ValueError("Embedding API returned an unexpected number of vectors")
        if any(len(vector) != settings.OPENAI_EMBEDDING_DIMENSIONS for vector in vectors):
            raise ValueError("Embedding API returned a vector with unexpected dimensions")
        return vectors


def query_embedding_text(question: str) -> str:
    return f"Вопрос водителя по ПДД Казахстана: {' '.join(question.split())}"


def reference_embedding_text(reference: LawReference, parents: Sequence[LawReference] = ()) -> str:
    # Standalone glossary definitions already name the term. Keep their original input.
    context = " ".join(parent.text for parent in parents if not parent.text.endswith("основные понятия:"))
    body = f"{context} {reference.text}" if context else reference.text
    return (
        "Правила дорожного движения Республики Казахстан. "
        f"Раздел: {reference.title}. Пункт: {reference.article_number}. "
        f"Текст: {body}"
    )
