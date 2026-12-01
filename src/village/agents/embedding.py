"""Optional relevance by meaning: pip install -e ".[embeddings]"."""

from collections.abc import Callable
from functools import lru_cache
from typing import Any

from village.models.content import RetrievalSettings

Vector = list[float]
EmbedFn = Callable[[str], Vector]


class EmbeddingRelevance:
    """Cosine similarity, usable wherever `keyword_overlap` is.

    Each memory is embedded once, when it is written. The same text is remembered by
    several NPCs, so vectors are kept by text.
    """

    def __init__(self, embed: EmbedFn) -> None:
        self._embed = embed
        self._vectors: dict[str, Vector] = {}
        # A query is compared to every memory, one after the other.
        self._query = lru_cache(maxsize=8)(embed)

    def index(self, text: str) -> None:
        """Compute the vector of a memory."""
        if text not in self._vectors:
            self._vectors[text] = self._embed(text)

    def __call__(self, query: str, text: str) -> float:
        """Similarity between 0 and 1."""
        self.index(text)
        a, b = self._query(query), self._vectors[text]
        return max(0.0, sum(x * y for x, y in zip(a, b)))


def load_relevance(settings: RetrievalSettings) -> EmbeddingRelevance | None:
    """The embedding backend if the settings ask for it."""
    if settings.relevance != "embedding":
        return None
    return EmbeddingRelevance(_sentence_transformer(settings.embedding_model))


def _sentence_transformer(name: str) -> EmbedFn:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise RuntimeError('embeddings need: pip install -e ".[embeddings]"') from error
    model: Any = SentenceTransformer(name)
    # Unit vectors, so that a dot product is a cosine.
    return lambda text: model.encode(text, normalize_embeddings=True).tolist()
