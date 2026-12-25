"""TF-IDF cosine similarity retriever for AeroGuard AI policy chunks."""

from __future__ import annotations

from typing import Any

from rag.embeddings import TfidfEmbeddings


class PolicyRetriever:
    """Retrieve relevant policy evidence chunks using TF-IDF + cosine similarity."""

    def __init__(self, chunks: list[dict[str, Any]], min_score: float = 0.03) -> None:
        self.chunks = chunks
        self.min_score = float(min_score)

        if not chunks:
            raise ValueError("No policy chunks available.")

        self.embeddings = TfidfEmbeddings()
        corpus_texts = [
            f"{chunk.get('section', '')} {chunk['content']}".strip()
            for chunk in chunks
        ]
        self.chunk_vectors = self.embeddings.fit_transform(corpus_texts)

    def search(
        self,
        question: str,
        top_k: int = 3,
        min_score: float | None = None,
    ) -> list[dict[str, Any]]:
        """Return top-k matching chunks above min_score ordered by similarity descending."""
        if not question or not question.strip():
            return []

        threshold = self.min_score if min_score is None else float(min_score)
        question_vector = self.embeddings.embed_query(question)
        similarities = self.embeddings.similarity_scores(question_vector, self.chunk_vectors)
        ranked_indices = similarities.argsort()[::-1]

        results: list[dict[str, Any]] = []
        for index in ranked_indices:
            score = float(similarities[index])
            if score <= 0.0 or score < threshold:
                continue

            chunk = self.chunks[index]
            results.append(
                {
                    "source": chunk["source"],
                    "chunk_id": chunk["chunk_id"],
                    "section": chunk.get("section", "Policy Section"),
                    "official_urls": list(chunk.get("official_urls") or []),
                    "content": chunk["content"],
                    "score": score,
                }
            )
            if len(results) >= top_k:
                break

        return results
