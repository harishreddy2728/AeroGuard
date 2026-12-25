"""Automated unit tests for AeroGuard AI RAG pipeline and PolicyAgent."""

from __future__ import annotations

import unittest

from agents.policy_agent import PolicyAgent
from rag.document_loader import load_policy_documents
from rag.embeddings import TfidfEmbeddings
from rag.retriever import PolicyRetriever
from rag.text_splitter import split_documents, split_text


class TestRAGPipeline(unittest.TestCase):
    """Verify document loading, section-aware splitting, TF-IDF embeddings, and retrieval."""

    def test_load_policy_documents_extracts_metadata_and_urls(self) -> None:
        docs = load_policy_documents()
        sources = {doc["source"] for doc in docs}
        self.assertEqual(
            sources,
            {"akasa_air_policy.txt", "indigo_policy.txt", "india_passenger_rights.txt"},
        )
        for doc in docs:
            self.assertTrue(doc["official_urls"], f"Expected URLs in {doc['source']}")

    def test_section_aware_splitter_creates_granular_chunks(self) -> None:
        docs = load_policy_documents()
        chunks = split_documents(docs)
        indigo_chunks = [c for c in chunks if c["source"] == "indigo_policy.txt"]
        self.assertGreaterEqual(len(indigo_chunks), 6)
        sections = {c["section"] for c in indigo_chunks}
        self.assertIn("2. REFUND POLICY", sections)
        self.assertIn("5. MISSED CONNECTIONS", sections)

    def test_split_text_rejects_invalid_params(self) -> None:
        with self.assertRaises(ValueError):
            split_text("hello world", chunk_size=0)
        with self.assertRaises(ValueError):
            split_text("hello world", chunk_size=10, overlap=10)

    def test_embeddings_and_retriever_filter_irrelevant_queries(self) -> None:
        docs = load_policy_documents()
        chunks = split_documents(docs)
        retriever = PolicyRetriever(chunks, min_score=0.05)

        refund_hits = retriever.search("credit card refund seven days working days", top_k=3)
        self.assertTrue(refund_hits)
        self.assertEqual(refund_hits[0]["source"], "india_passenger_rights.txt")
        self.assertTrue(refund_hits[0]["official_urls"])

        noise_hits = retriever.search("quantum entanglement astrophysics", top_k=3)
        self.assertEqual(noise_hits, [])
        self.assertEqual(retriever.search("   "), [])

    def test_tfidf_embeddings_requires_fit_before_query(self) -> None:
        emb = TfidfEmbeddings()
        with self.assertRaises(RuntimeError):
            emb.embed_query("refund")


class TestPolicyAgent(unittest.TestCase):
    """Verify airline isolation, citations, missing-policy detection, and grounded summaries."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.agent = PolicyAgent()

    def test_indigo_query_excludes_akasa_documents(self) -> None:
        res = self.agent.investigate_policy(
            "Am I eligible for a refund after my flight was cancelled?",
            airline="IndiGo",
            disruption_type="airline_cancellation",
        )
        self.assertTrue(res["success"])
        self.assertTrue(res["airline_policy_found"])
        sources = {ref["source"] for ref in res["retrieved_policies"]}
        self.assertNotIn("akasa_air_policy.txt", sources)
        self.assertIn("indigo_policy.txt", sources)
        self.assertTrue(res["citations"])
        self.assertTrue(res["official_urls"])
        self.assertTrue(res["verification_required"])
        self.assertFalse(res["policy_verification"]["eligibility_confirmed"])
        self.assertIn("Generated explanation", res["generated_explanation"])

    def test_akasa_query_excludes_indigo_documents(self) -> None:
        res = self.agent.investigate_policy(
            "What happens if Akasa cancels my flight?",
            airline="Akasa Air",
        )
        self.assertTrue(res["success"])
        self.assertTrue(res["airline_policy_found"])
        sources = {ref["source"] for ref in res["retrieved_policies"]}
        self.assertNotIn("indigo_policy.txt", sources)
        self.assertIn("akasa_air_policy.txt", sources)

    def test_missing_airline_document_is_explicitly_flagged(self) -> None:
        res = self.agent.investigate_policy(
            "What compensation applies if Lufthansa cancels my flight?",
            airline="Lufthansa",
            disruption_type="airline_cancellation",
        )
        self.assertEqual(res["airline"], "lufthansa")
        self.assertFalse(res["airline_policy_found"])
        self.assertTrue(
            any("lufthansa" in msg.lower() for msg in res["missing_information"])
        )

    def test_multiple_questions_deduplicate_citations(self) -> None:
        res = self.agent.investigate_multiple_policies(
            [
                "Am I eligible for a refund after cancellation?",
                "What if I miss a connecting flight?",
            ],
            airline="IndiGo",
            disruption_type="missed_connection",
        )
        self.assertTrue(res["success"])
        self.assertEqual(len(res["question_results"]), 2)
        keys = [(r["source"], r["chunk_id"]) for r in res["retrieved_policies"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(res["citations"])

    def test_empty_question_returns_structured_error(self) -> None:
        res = self.agent.investigate_policy("   ")
        self.assertFalse(res["success"])
        self.assertEqual(res["retrieved_policies"], [])
        self.assertTrue(res["verification_required"])


if __name__ == "__main__":
    unittest.main()
