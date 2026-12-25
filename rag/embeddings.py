"""Lightweight TF-IDF embedding helper suited for low-memory environments."""

from __future__ import annotations

from typing import Sequence

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class TfidfEmbeddings:
    """Free, lightweight TF-IDF vector embeddings with unigrams and bigrams."""

    def __init__(self) -> None:
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._fitted = False

    def fit_transform(self, texts: Sequence[str]):
        """Fit the vocabulary on corpus texts and return sparse L2-normalized vectors."""
        if not texts:
            raise ValueError("Cannot fit embeddings on an empty corpus.")
        self._fitted = True
        return self.vectorizer.fit_transform(texts)

    def embed_query(self, query: str):
        """Transform a query string into the fitted TF-IDF vector space."""
        if not self._fitted:
            raise RuntimeError("TfidfEmbeddings must be fitted before calling embed_query.")
        return self.vectorizer.transform([query])

    @staticmethod
    def similarity_scores(query_vector, corpus_vectors):
        """Compute cosine similarity between a single query vector and corpus matrix."""
        return cosine_similarity(query_vector, corpus_vectors).flatten()
