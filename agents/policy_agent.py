"""Airline Policy Research Agent for AeroGuard AI."""

from __future__ import annotations

import logging
import re
from typing import Any

from rag.document_loader import load_policy_documents
from rag.retriever import PolicyRetriever
from rag.text_splitter import split_documents

logger = logging.getLogger(__name__)


class PolicyAgent:
    """Retrieve and cite airline and statutory passenger-rights policies without inventing rules."""

    AIRLINE_ALIASES: dict[str, list[str]] = {
        "akasa air": ["akasa", "akasa air", "qp"],
        "air india express": ["air india express", "ix"],
        "air india": ["air india", "ai"],
        "indigo": ["indigo", "6e"],
        "spicejet": ["spicejet", "spice jet", "sg"],
        "vistara": ["vistara", "uk"],
        "go first": ["go first", "gofirst"],
    }

    DISRUPTION_KEYWORDS: dict[str, list[str]] = {
        "airline_cancellation": [
            "cancelled by airline",
            "canceled by airline",
            "airline cancellation",
            "flight cancelled",
            "flight canceled",
            "cancelled flight",
            "canceled flight",
            "cancelled",
            "canceled",
        ],
        "passenger_cancellation": [
            "cancel my flight",
            "cancel my ticket",
            "passenger cancellation",
            "i want to cancel",
            "cancel booking",
        ],
        "delay": [
            "delayed flight",
            "flight delay",
            "delay",
            "delayed",
        ],
        "missed_connection": [
            "missed connection",
            "miss connecting",
            "miss my connecting flight",
            "connecting flight",
            "missed my connection",
        ],
        "rescheduling": [
            "rescheduled",
            "reschedule",
            "schedule change",
            "changed flight time",
        ],
    }

    POLICY_KEYWORDS: dict[str, list[str]] = {
        "refund": [
            "refund",
            "money back",
            "refunded",
            "refund eligibility",
            "refund amount",
        ],
        "compensation": [
            "compensation",
            "compensate",
            "financial compensation",
            "payout",
        ],
        "alternative_flight": [
            "alternative flight",
            "alternate flight",
            "replacement flight",
            "rebooking",
            "rebook",
        ],
        "cancellation_fee": [
            "cancellation fee",
            "cancellation charges",
            "penalty",
            "deduction",
        ],
        "meals_and_assistance": [
            "meals",
            "refreshments",
            "accommodation",
            "assistance",
            "hotel",
        ],
        "missed_connection": [
            "missed connection",
            "connecting flight",
            "same ticket",
            "connection",
        ],
    }

    def __init__(self, policy_dir: str | None = None, min_score: float = 0.03) -> None:
        logger.info("Initializing AeroGuard Policy Intelligence Agent...")
        documents = load_policy_documents(policy_dir=policy_dir)
        if not documents:
            raise ValueError("No policy documents found.")

        chunks = split_documents(documents)
        if not chunks:
            raise ValueError("No policy chunks available.")

        self.documents = documents
        self.chunks = chunks
        self.retriever = PolicyRetriever(chunks, min_score=min_score)
        logger.info("Policy Intelligence Agent initialized (%d chunks).", len(chunks))

    @staticmethod
    def normalize_text(text: Any) -> str:
        return re.sub(r"\s+", " ", str(text or "").lower()).strip()

    def identify_airline(self, question: str, airline: str | None = None) -> str | None:
        """Identify canonical airline name from explicit parameter or question text."""
        if airline:
            airline_text = self.normalize_text(airline)
            for name, aliases in self.AIRLINE_ALIASES.items():
                if airline_text == name or airline_text in aliases:
                    return name
            return airline_text

        question_text = self.normalize_text(question)
        for name, aliases in sorted(
            self.AIRLINE_ALIASES.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            for alias in aliases:
                pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
                if re.search(pattern, question_text):
                    return name

        return None

    def identify_disruption(self, question: str, disruption_type: str | None = None) -> str:
        if disruption_type and str(disruption_type).strip():
            return str(disruption_type).strip()

        question_text = self.normalize_text(question)
        for category, keywords in self.DISRUPTION_KEYWORDS.items():
            if any(keyword in question_text for keyword in keywords):
                return category
        return "general"

    def identify_policy_category(self, question: str) -> str:
        question_text = self.normalize_text(question)
        for category, keywords in self.POLICY_KEYWORDS.items():
            if any(keyword in question_text for keyword in keywords):
                return category
        return "general"

    def identify_document_airline(self, source: str, content: str) -> str:
        """Classify a document chunk as 'government', a canonical airline, or 'unknown'."""
        source_text = self.normalize_text(source)
        content_text = str(content or "")
        header_text = content_text[:1000].lower()

        if (
            "india_passenger_rights" in source_text
            or "government passenger guidance" in header_text
            or "official government passenger" in header_text
            or "ministry of civil aviation" in header_text
            or "dgca - civil aviation requirements" in header_text
        ):
            return "government"

        airline_match = re.search(r"(?im)^\s*Airline\s*:\s*(.+?)\s*$", content_text)
        if airline_match:
            airline_name = self.normalize_text(airline_match.group(1))
            identified = self.identify_airline("", airline=airline_name)
            return identified or "unknown"

        for airline, aliases in self.AIRLINE_ALIASES.items():
            for alias in [airline] + aliases:
                if len(alias) >= 4 and self.normalize_text(alias) in source_text:
                    return airline

        return "unknown"

    def is_relevant_document(
        self,
        document_airline: str | None,
        requested_airline: str | None,
    ) -> bool:
        """Restrict airline-specific chunks to the matching carrier while keeping government docs."""
        doc_airline = self.normalize_text(document_airline or "unknown")

        if doc_airline == "government":
            return True
        if doc_airline in ("unknown", ""):
            return False
        if not requested_airline:
            return False

        return doc_airline == self.normalize_text(requested_airline)

    def _build_citations(self, references: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Build structured source citations from retrieved evidence chunks."""
        citations: list[dict[str, Any]] = []
        for idx, ref in enumerate(references, start=1):
            citations.append(
                {
                    "citation_id": f"C{idx}",
                    "source": ref.get("source"),
                    "section": ref.get("section", "Policy Section"),
                    "chunk_id": ref.get("chunk_id"),
                    "similarity": ref.get("similarity"),
                    "document_airline": ref.get("document_airline"),
                    "official_urls": list(ref.get("official_urls") or []),
                }
            )
        return citations

    def _identify_missing_information(
        self,
        identified_airline: str | None,
        references: list[dict[str, Any]],
        disruption_type: str,
    ) -> list[str]:
        """Flag missing airline documents or booking details required for eligibility."""
        missing: list[str] = []

        has_airline_doc = any(
            ref.get("document_airline") == identified_airline
            for ref in references
            if identified_airline
        )
        if identified_airline and not has_airline_doc:
            missing.append(
                f"No carrier-specific policy document for '{identified_airline}' is in the local knowledge base; "
                "only general statutory passenger guidance was checked."
            )
        elif not identified_airline:
            missing.append(
                "Disrupted airline was not specified; carrier-specific fare and cancellation rules could not be matched."
            )

        if disruption_type == "missed_connection":
            missing.append(
                "Verify whether connecting segments were issued under a single ticket/PNR or separate bookings."
            )
        elif disruption_type == "airline_cancellation":
            missing.append(
                "Verify advance notice timing given by the airline and whether extraordinary circumstances apply."
            )
        else:
            missing.append(
                "Verify fare class/ticket conditions, booking channel, and disruption cause with the airline."
            )

        return missing

    def _build_grounded_explanation(
        self,
        question: str,
        references: list[dict[str, Any]],
        missing_info: list[str],
    ) -> str:
        """Produce a strictly evidence-grounded explanation clearly separate from raw excerpts."""
        if not references:
            return (
                "No matching policy excerpts were found in the local policy knowledge base for: "
                f"'{question}'. Do not assume refund or compensation eligibility without checking official carrier terms."
            )

        lines = [
            "Generated explanation based strictly on retrieved policy excerpts (not legal advice or confirmed eligibility):"
        ]
        for idx, ref in enumerate(references, start=1):
            snippet = ref["content"].strip()
            if len(snippet) > 260:
                snippet = snippet[:257].rstrip() + "..."
            lines.append(
                f"- [C{idx}] ({ref['source']} · {ref.get('section', 'Policy Section')}): {snippet}"
            )

        if missing_info:
            lines.append("Uncertainties / items requiring verification:")
            for item in missing_info:
                lines.append(f"- {item}")

        return "\n".join(lines)

    def investigate_policy(
        self,
        question: str,
        airline: str | None = None,
        disruption_type: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve relevant policy evidence with citations and explicit uncertainty flags."""
        if not isinstance(question, str) or not question.strip():
            return {
                "success": False,
                "error": "Please enter a valid policy question.",
                "retrieved_policies": [],
                "retrieved_evidence": [],
                "citations": [],
                "official_urls": [],
                "missing_information": ["Policy question was empty."],
                "generated_explanation": "",
                "verification_required": True,
                "official_verification_completed": False,
            }

        identified_airline = self.identify_airline(question, airline)
        identified_disruption = self.identify_disruption(question, disruption_type)
        policy_category = self.identify_policy_category(question)

        search_query = (
            f"{question} {identified_disruption.replace('_', ' ')} "
            f"{policy_category.replace('_', ' ')} passenger rights eligibility rules"
        )

        raw_results = self.retriever.search(search_query, top_k=12)

        references: list[dict[str, Any]] = []
        for result in raw_results:
            source = result.get("source", "Unknown")
            content = result.get("content", "")
            document_airline = self.identify_document_airline(source, content)

            if not self.is_relevant_document(document_airline, identified_airline):
                continue

            similarity = round(float(result.get("score", 0.0)), 3)
            # Prefer airline-specific documents lightly on tie/close scores without hiding raw score.
            priority_boost = 0.05 if (identified_airline and document_airline == identified_airline) else 0.0

            references.append(
                {
                    "source": source,
                    "section": result.get("section", "Policy Section"),
                    "chunk_id": result.get("chunk_id"),
                    "similarity": similarity,
                    "_rank_score": similarity + priority_boost,
                    "content": content,
                    "document_airline": document_airline,
                    "official_urls": list(result.get("official_urls") or []),
                    "matched_questions": [question],
                }
            )

        references.sort(key=lambda item: (item["_rank_score"], item["similarity"]), reverse=True)
        references = references[:3]
        for ref in references:
            ref.pop("_rank_score", None)

        if not references:
            missing_info = self._identify_missing_information(
                identified_airline, [], identified_disruption
            )
            return {
                "success": False,
                "question": question,
                "airline": identified_airline,
                "disruption_type": identified_disruption,
                "policy_category": policy_category,
                "airline_policy_found": False,
                "retrieved_policies": [],
                "retrieved_evidence": [],
                "citations": [],
                "official_urls": [],
                "missing_information": missing_info,
                "generated_explanation": self._build_grounded_explanation(
                    question, [], missing_info
                ),
                "error": (
                    "No applicable policy document was found. "
                    "An official airline policy document may be missing."
                ),
                "verification_required": True,
                "official_verification_completed": False,
            }

        citations = self._build_citations(references)
        official_urls = list(
            dict.fromkeys(
                url
                for ref in references
                for url in ref.get("official_urls", [])
            )
        )
        missing_info = self._identify_missing_information(
            identified_airline, references, identified_disruption
        )
        airline_policy_found = any(
            ref.get("document_airline") == identified_airline
            for ref in references
            if identified_airline
        )
        generated_explanation = self._build_grounded_explanation(
            question, references, missing_info
        )

        return {
            "success": True,
            "question": question,
            "airline": identified_airline,
            "disruption_type": identified_disruption,
            "policy_category": policy_category,
            "airline_policy_found": airline_policy_found,
            "retrieved_policies": references,
            "retrieved_evidence": references,
            "citations": citations,
            "official_urls": official_urls,
            "missing_information": missing_info,
            "generated_explanation": generated_explanation,
            "policy_verification": {
                "retrieval_successful": True,
                "official_verification_completed": False,
                "verification_required": True,
                "eligibility_confirmed": False,
            },
            "verification_required": True,
            "official_verification_completed": False,
            "message": (
                "Relevant policy references retrieved. "
                "Official policy verification and passenger eligibility checks are still required."
            ),
        }

    def investigate_multiple_policies(
        self,
        questions: list[str],
        airline: str | None = None,
        disruption_type: str | None = None,
    ) -> dict[str, Any]:
        """Investigate multiple policy questions and aggregate deduplicated citations."""
        cleaned_questions = list(
            dict.fromkeys(q.strip() for q in questions if isinstance(q, str) and q.strip())
        )
        if not cleaned_questions:
            return self.investigate_policy("", airline=airline, disruption_type=disruption_type)

        question_results: list[dict[str, Any]] = []
        unique_refs: dict[tuple[Any, Any], dict[str, Any]] = {}
        missing_info: list[str] = []

        for question in cleaned_questions:
            res = self.investigate_policy(question, airline=airline, disruption_type=disruption_type)
            question_results.append(res)
            for item in res.get("missing_information", []):
                if item not in missing_info:
                    missing_info.append(item)
            for ref in res.get("retrieved_policies", []):
                key = (ref.get("source"), ref.get("chunk_id"))
                if key not in unique_refs:
                    copy_ref = ref.copy()
                    copy_ref["question"] = question
                    unique_refs[key] = copy_ref
                else:
                    if question not in unique_refs[key]["matched_questions"]:
                        unique_refs[key]["matched_questions"].append(question)
                    if ref["similarity"] > unique_refs[key]["similarity"]:
                        unique_refs[key]["similarity"] = ref["similarity"]

        deduped = sorted(unique_refs.values(), key=lambda x: x["similarity"], reverse=True)
        citations = self._build_citations(deduped)
        official_urls = list(
            dict.fromkeys(url for ref in deduped for url in ref.get("official_urls", []))
        )
        any_success = any(item.get("success") for item in question_results)
        airline_policy_found = any(item.get("airline_policy_found") for item in question_results)

        return {
            "success": any_success,
            "airline": self.identify_airline(" ".join(cleaned_questions), airline),
            "disruption_type": disruption_type,
            "airline_policy_found": airline_policy_found,
            "question_results": question_results,
            "retrieved_policies": deduped,
            "retrieved_evidence": deduped,
            "citations": citations,
            "official_urls": official_urls,
            "missing_information": missing_info,
            "generated_explanation": self._build_grounded_explanation(
                "; ".join(cleaned_questions), deduped, missing_info
            ),
            "policy_verification": {
                "retrieval_successful": any_success,
                "official_verification_completed": False,
                "verification_required": True,
                "eligibility_confirmed": False,
            },
            "verification_required": True,
            "official_verification_completed": False,
            "message": (
                "Relevant policy references retrieved across questions. "
                "Official policy verification and passenger eligibility checks are still required."
            ),
        }
