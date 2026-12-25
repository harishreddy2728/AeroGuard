"""Interactive Recovery Chat Assistant grounded in case data and retrieved policy evidence."""

from __future__ import annotations

import logging
import re
from typing import Any

from agents.policy_agent import PolicyAgent

logger = logging.getLogger(__name__)


class RecoveryChatAgent:
    """Guide passengers through disruptions, alternatives, rankings, policy evidence, and approval."""

    BOOKING_INTENT_KEYWORDS = (
        "book it",
        "book this",
        "confirm booking",
        "confirmed booking",
        "issue ticket",
        "issue my ticket",
        "reserve now",
        "is my flight booked",
        "am i booked",
        "ticket confirmed",
        "pnr generated",
    )

    APPROVAL_INTENT_KEYWORDS = (
        "approve",
        "approval",
        "accept recommendation",
        "how do i select",
        "next step",
        "proceed",
    )

    RANKING_INTENT_KEYWORDS = (
        "why",
        "rank",
        "score",
        "breakdown",
        "decision",
        "weight",
        "recommended",
        "best option",
    )

    ALTERNATIVES_INTENT_KEYWORDS = (
        "alternative",
        "alternatives",
        "other flight",
        "other flights",
        "options",
        "compare",
        "layover",
        "cheaper",
        "faster",
    )

    VALIDATION_INTENT_KEYWORDS = (
        "valid",
        "validation",
        "mct",
        "connection time",
        "warning",
        "safe",
        "risk",
        "feasible",
    )

    POLICY_INTENT_KEYWORDS = (
        "policy",
        "refund",
        "compensation",
        "compensate",
        "rights",
        "dgca",
        "rebook",
        "rebooking",
        "meal",
        "hotel",
        "assistance",
        "credit shell",
        "cancellation fee",
        "entitled",
    )

    DISRUPTION_KEYWORDS = (
        "cancelled",
        "canceled",
        "delay",
        "delayed",
        "missed",
        "connecting",
        "rescheduled",
        "stranded",
    )

    def __init__(self, policy_agent: PolicyAgent | None = None) -> None:
        self._policy_agent = policy_agent

    def _get_policy_agent(self) -> PolicyAgent:
        if self._policy_agent is None:
            self._policy_agent = PolicyAgent()
        return self._policy_agent

    @staticmethod
    def _all_case_flights(case: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not isinstance(case, dict):
            return []
        rec = case.get("Recommended")
        alts = case.get("Alternatives") or []
        flights: list[dict[str, Any]] = []
        if isinstance(rec, dict):
            flights.append(rec)
        for item in alts:
            if isinstance(item, dict):
                flights.append(item)
        return flights

    def _detect_intent(self, message: str, case: dict[str, Any] | None) -> str:
        lower = message.lower()

        if any(kw in lower for kw in self.BOOKING_INTENT_KEYWORDS):
            return "booking_safeguard"
        if any(kw in lower for kw in self.POLICY_INTENT_KEYWORDS):
            return "policy_question"
        if any(kw in lower for kw in self.APPROVAL_INTENT_KEYWORDS):
            return "approval_guidance"
        if any(kw in lower for kw in self.VALIDATION_INTENT_KEYWORDS):
            return "validation_check"
        if any(kw in lower for kw in self.RANKING_INTENT_KEYWORDS):
            return "explain_ranking"
        if any(kw in lower for kw in self.ALTERNATIVES_INTENT_KEYWORDS):
            return "explain_alternatives"
        if any(kw in lower for kw in self.DISRUPTION_KEYWORDS) or not case:
            return "disruption_intake"
        return "general_help"

    def _extract_intake_questions(self, message: str, case: dict[str, Any] | None) -> tuple[str, list[str]]:
        policy_agent = self._get_policy_agent()
        disruption = policy_agent.identify_disruption(message)
        airline = policy_agent.identify_airline(message)
        iata_codes = re.findall(r"\b[A-Z]{3}\b", message)

        follow_ups: list[str] = []
        if len(iata_codes) < 2 and not case:
            follow_ups.append("What are your origin and destination airports or cities?")
        if not case:
            follow_ups.append("What is your target departure date (YYYY-MM-DD)?")
        if not airline and not (case and case.get("Disrupted Airline")):
            follow_ups.append("Which airline operated your disrupted flight?")
        if disruption == "missed_connection":
            follow_ups.append("Were both connecting flights booked on the same ticket/PNR or separate tickets?")
        elif disruption == "airline_cancellation":
            follow_ups.append("How far in advance did the airline notify you of the cancellation?")
        follow_ups.append(
            "Which priority matters most right now: Lowest Ticket Price, Earliest Arrival, Fewest Layovers, or Balanced Option?"
        )

        detected_parts = []
        if disruption != "general":
            detected_parts.append(f"disruption type **{disruption.replace('_', ' ')}**")
        if airline:
            detected_parts.append(f"airline **{airline.title()}**")
        if iata_codes:
            detected_parts.append(f"airport code(s) **{', '.join(iata_codes)}**")

        intro = (
            "I noted " + ", ".join(detected_parts) + "."
            if detected_parts
            else "I am ready to help you recover from your flight disruption."
        )
        if case:
            intro += (
                f" Active case **{case.get('Case ID')}** ({case.get('Departure')} → "
                f"{case.get('Destination')} on {case.get('Date')}) is loaded."
            )
        else:
            intro += " To launch a recovery search, please share a few missing details:"

        reply = intro + "\n\n**Clarifying questions:**\n" + "\n".join(f"- {q}" for q in follow_ups)
        return reply, follow_ups

    def _handle_booking_safeguard(self, case: dict[str, Any] | None) -> tuple[str, list[str]]:
        if not case:
            return (
                "AeroGuard AI **cannot issue airline tickets or confirm bookings**. "
                "No recovery case is currently active, and no reservation has been made.",
                ["Would you like to submit a recovery case in New Recovery Case first?"],
            )

        rec = case.get("Recommended") or {}
        flight_label = f"{rec.get('airline', 'Airline')} {rec.get('flight_code', '')}".strip()
        status = case.get("Status", "Analyzed · Awaiting Approval")

        reply = (
            f"**No booking has been confirmed or ticketed.**\n\n"
            f"- **Case ID:** {case.get('Case ID')}\n"
            f"- **Selected Option:** {flight_label or 'Not selected'}\n"
            f"- **Current Status:** {status}\n"
            f"- **Booking Authorized:** {bool(case.get('Booking Authorized', False))}\n\n"
            "All fares and schedules shown come from search results only (not live confirmed airline inventory). "
            "Even after you click **Approve Recommendation**, AeroGuard AI records your preference locally "
            "without issuing a ticket—you must complete rebooking or payment directly with the airline or an authorized booking provider."
        )
        return reply, [
            "Would you like me to review the validation checks or policy evidence before you contact the airline?"
        ]

    def _handle_explain_alternatives(self, case: dict[str, Any] | None) -> tuple[str, list[str]]:
        flights = self._all_case_flights(case)
        if not flights:
            return (
                "No recovery flight alternatives are loaded yet. Please create a recovery case first so I can compare options.",
                ["What route and departure date should we search?"],
            )

        lines = [
            f"Here are the **{len(flights)}** ranked search options for **{case.get('Departure')} → {case.get('Destination')}** "
            "(search results only — live seat availability not confirmed):\n"
        ]
        for flight in flights[:5]:
            fare = flight.get("price_inr")
            fare_str = f"₹{fare:,.0f}" if isinstance(fare, (int, float)) else "N/A"
            lines.append(
                f"- **#{flight.get('rank', '?')} {flight.get('airline', 'Airline')} {flight.get('flight_code', '')}**: "
                f"{fare_str} · {flight.get('duration_label', 'N/A')} · {flight.get('stops', 0)} stop(s) · "
                f"Score **{flight.get('score', 'N/A')}/100** · Validation: **{flight.get('validation_status', 'REVIEW REQUIRED')}**"
            )

        return "\n".join(lines), [
            "Would you like a score breakdown for why #1 beat #2, or details on layover/validation checks?"
        ]

    def _handle_explain_ranking(self, case: dict[str, Any] | None) -> tuple[str, list[str]]:
        flights = self._all_case_flights(case)
        if not flights:
            return (
                "No ranked flights are available yet. Run a recovery search first so I can explain the Decision Agent scoring.",
                ["Which priorities matter most to you (Price, Earliest Arrival, Fewest Layovers, Balanced)?"],
            )

        rec = flights[0]
        breakdown = rec.get("score_breakdown") or {}
        parts = [
            f"{k.replace('_', ' ').title()}: {v:.2f}"
            for k, v in breakdown.items()
            if isinstance(v, (int, float))
        ]
        priorities = ", ".join(case.get("Priority") or ["Balanced Option"])
        reply = (
            f"**Why #{rec.get('rank', 1)} ({rec.get('airline', '')} {rec.get('flight_code', '')}) ranked first:**\n\n"
            f"- **Priorities evaluated:** {priorities}\n"
            f"- **Composite AI Score:** {rec.get('score', 'N/A')}/100\n"
            f"- **Score Breakdown:** {', '.join(parts) if parts else 'Not available'}\n"
            f"- **Decision Agent Rationale:** {rec.get('recommendation_reason', 'Not available')}"
        )

        if len(flights) > 1:
            runner_up = flights[1]
            reply += (
                f"\n\nBy comparison, **#2 ({runner_up.get('airline', '')} {runner_up.get('flight_code', '')})** "
                f"scored **{runner_up.get('score', 'N/A')}/100**."
            )

        return reply, [
            "Would you like to compare the validation warnings or select a different alternative?"
        ]

    def _handle_validation_check(self, case: dict[str, Any] | None) -> tuple[str, list[str]]:
        if not case or not case.get("Validation"):
            return (
                "No validation report is loaded yet. Run a recovery case first to inspect MCT, data completeness, and policy checks.",
                ["Would you like to run a new recovery case?"],
            )

        val = case["Validation"]
        status = val.get("status", "REVIEW REQUIRED")
        errors = val.get("errors") or []
        warnings = val.get("warnings") or []
        lines = [
            f"**Validation Status:** **{status}** (`valid={val.get('valid', False)}`, `booking_authorized={val.get('booking_authorized', False)}`)"
        ]
        if errors:
            lines.append("\n**Errors:**\n" + "\n".join(f"- {e}" for e in errors))
        if warnings:
            lines.append("\n**Warnings & Safeguards:**\n" + "\n".join(f"- {w}" for w in warnings))

        return "\n".join(lines), [
            "Would you like help interpreting a specific layover warning or proceeding to human approval?"
        ]

    def _handle_policy_question(
        self,
        message: str,
        case: dict[str, Any] | None,
    ) -> tuple[str, list[str], list[dict[str, Any]]]:
        agent = self._get_policy_agent()
        airline = (case or {}).get("Disrupted Airline") or None
        disruption = (case or {}).get("Disruption") or None
        result = agent.investigate_policy(message, airline=airline, disruption_type=disruption)

        citations = result.get("citations") or []
        missing = result.get("missing_information") or []
        explanation = result.get("generated_explanation") or result.get("error") or ""

        lines = [explanation]
        if result.get("official_urls"):
            lines.append("\n**Official Sources to Verify:**")
            for url in result["official_urls"]:
                lines.append(f"- {url}")

        follow_ups = list(missing[:2]) if missing else [
            "Do you have your booking fare type or airline cancellation notice time to verify eligibility?"
        ]
        return "\n".join(lines), follow_ups, citations

    def _handle_approval_guidance(self, case: dict[str, Any] | None) -> tuple[str, list[str]]:
        if not case:
            return (
                "No recovery case is loaded yet. Submit a disruption case first, inspect the ranked options and validation status, "
                "and then review the recommendation before approving.",
                ["Would you like to create a recovery case?"],
            )

        rec = case.get("Recommended") or {}
        fare = rec.get("price_inr")
        fare_str = f"₹{fare:,.0f}" if isinstance(fare, (int, float)) else "Unavailable"
        already_approved = case.get("Status") == "Recovered" or case.get("Approval Status") == "approved"

        if already_approved:
            return (
                f"Case **{case.get('Case ID')}** is already marked as approved for "
                f"**{rec.get('airline', '')} {rec.get('flight_code', '')}** ({fare_str}). "
                "Duplicate approval is blocked, and remember: **no airline booking has been issued**.",
                ["Would you like to review the policy enquiry draft or export the case report?"],
            )

        reply = (
            f"**Human Approval Checklist for {case.get('Case ID')}:**\n\n"
            f"1. **Selected Option:** {rec.get('airline', 'Airline')} {rec.get('flight_code', '')} "
            f"({rec.get('route', 'Route N/A')})\n"
            f"2. **Search Fare:** {fare_str} *(search result only; not a confirmed fare)*\n"
            f"3. **Validation Status:** {rec.get('validation_status', 'REVIEW REQUIRED')}\n"
            f"4. **Action:** Review the Validation Report & Policy Evidence tabs, then click "
            "**APPROVE RECOMMENDATION** on the case details panel (or select another option from Ranked Alternatives first).\n\n"
            "Approval records your selection locally and never places an automated airline booking."
        )
        return reply, [
            "Would you like me to explain the validation warnings or policy citations before you approve?"
        ]

    def respond(
        self,
        user_message: str,
        case: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Process a passenger chat turn and return a grounded, safeguard-compliant reply."""
        message = str(user_message or "").strip()
        if not message:
            return {
                "reply": "Please type a question about your disruption, flight alternatives, ranking scores, airline policy, or approval steps.",
                "intent": "general_help",
                "follow_up_questions": [
                    "What happened to your flight (cancelled, delayed, or missed connection)?"
                ],
                "citations": [],
                "requires_human_approval": True,
                "booking_confirmed": False,
            }

        intent = self._detect_intent(message, case)
        citations: list[dict[str, Any]] = []
        follow_ups: list[str] = []

        if intent == "booking_safeguard":
            reply, follow_ups = self._handle_booking_safeguard(case)
        elif intent == "policy_question":
            reply, follow_ups, citations = self._handle_policy_question(message, case)
        elif intent == "approval_guidance":
            reply, follow_ups = self._handle_approval_guidance(case)
        elif intent == "validation_check":
            reply, follow_ups = self._handle_validation_check(case)
        elif intent == "explain_ranking":
            reply, follow_ups = self._handle_explain_ranking(case)
        elif intent == "explain_alternatives":
            reply, follow_ups = self._handle_explain_alternatives(case)
        elif intent == "disruption_intake":
            reply, follow_ups = self._extract_intake_questions(message, case)
        else:
            reply = (
                "I can help explain your recovery alternatives, Decision Agent ranking breakdown, "
                "airline/DGCA policy evidence, validation warnings, and human approval steps."
            )
            if case:
                rec = case.get("Recommended") or {}
                reply += (
                    f" Active case **{case.get('Case ID')}** recommends "
                    f"**{rec.get('airline', '')} {rec.get('flight_code', '')}** "
                    f"(score {rec.get('score', 'N/A')}/100, validation {rec.get('validation_status', 'REVIEW REQUIRED')})."
                )
            follow_ups = [
                "Ask e.g. 'Why was this flight ranked #1?', 'Am I eligible for a refund?', or 'Guide me through approval'."
            ]

        return {
            "reply": reply,
            "intent": intent,
            "follow_up_questions": follow_ups,
            "citations": citations,
            "requires_human_approval": True,
            "booking_confirmed": False,
        }
