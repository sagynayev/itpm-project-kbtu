from collections.abc import Sequence

from django.conf import settings
from openai import OpenAI

from pdd.models import LawReference


class OpenAIEmbeddingService:
    """Small, batch-friendly wrapper around the OpenAI embeddings endpoint."""

    def __init__(self, client=None):
        self.client = client or OpenAI(
            api_key=settings.OPENAI_API_KEY,
            timeout=settings.OPENAI_TIMEOUT_SECONDS,
            max_retries=2,
        )

    def embed_query(self, question: str) -> list[float]:
        return self.embed_many([query_embedding_text(question)])[0]

    def embed_references(self, references: Sequence[LawReference]) -> list[list[float]]:
        return self.embed_many([reference_embedding_text(item) for item in references])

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


def reference_embedding_text(reference: LawReference) -> str:
    return (
        "Правила дорожного движения Республики Казахстан. "
        f"Раздел: {reference.title}. Пункт: {reference.article_number}. "
        f"Текст: {reference.text}"
    )
