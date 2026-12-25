"""LangGraph node implementations for the AeroGuard AI recovery workflow."""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any

from agents.airport_agent import find_airport
from agents.decision_agent import DecisionAgent
from agents.flight_agent import search_flights
from agents.policy_agent import PolicyAgent
from agents.validation_agent import ValidationAgent

logger = logging.getLogger(__name__)

# =====================================================
# SHARED AGENT SINGLETONS
# =====================================================

_policy_agent: PolicyAgent | None = None
_decision_agent: DecisionAgent | None = None
_validation_agent: ValidationAgent | None = None

TRANSIENT_ERROR_MARKERS = (
    "timeout",
    "timed out",
    "connectionerror",
    "connection aborted",
    "connection reset",
    "temporarily unavailable",
    "502",
    "503",
    "504",
    "429",
    "rate limit",
)


def get_policy_agent() -> PolicyAgent:
    global _policy_agent
    if _policy_agent is None:
        _policy_agent = PolicyAgent()
    return _policy_agent


def get_decision_agent() -> DecisionAgent:
    global _decision_agent
    if _decision_agent is None:
        _decision_agent = DecisionAgent()
    return _decision_agent


def get_validation_agent() -> ValidationAgent:
    global _validation_agent
    if _validation_agent is None:
        _validation_agent = ValidationAgent()
    return _validation_agent


def _trace_entry(
    agent: str,
    status: str,
    summary: str,
    started_at: float,
) -> list[dict[str, Any]]:
    """Build a single-item execution trace update for LangGraph state."""
    return [
        {
            "agent": agent,
            "status": status,
            "summary": summary,
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_ms": round((time.perf_counter() - started_at) * 1000.0, 2),
        }
    ]


def _is_transient_search_error(error_message: str) -> bool:
    """Return True when a flight search error looks transient and safe to retry."""
    lower = str(error_message or "").lower()
    if "api key" in lower or "invalid" in lower:
        return False
    return any(marker in lower for marker in TRANSIENT_ERROR_MARKERS)


# =====================================================
# NODE 1: AIRPORT IDENTIFICATION
# =====================================================


def airport_node(state: dict[str, Any]) -> dict[str, Any]:
    """Resolve origin and destination inputs into validated IATA airport codes."""
    started = time.perf_counter()
    logger.info("Executing airport_node.")

    try:
        origin = str(state.get("origin") or "").strip()
        destination = str(state.get("destination") or "").strip()

        origin_result = find_airport(origin)
        if not origin_result.get("success"):
            error = origin_result.get("error", "Origin airport could not be identified.")
            return {
                "success": False,
                "failed_stage": "Airport Identification",
                "error": error,
                "execution_trace": _trace_entry("01 | Airport Identification", "FAILED", error, started),
            }

        destination_result = find_airport(destination)
        if not destination_result.get("success"):
            error = destination_result.get("error", "Destination airport could not be identified.")
            return {
                "success": False,
                "failed_stage": "Airport Identification",
                "error": error,
                "execution_trace": _trace_entry("01 | Airport Identification", "FAILED", error, started),
            }

        origin_code = origin_result["code"]
        destination_code = destination_result["code"]

        if origin_code == destination_code:
            error = "Origin and destination must be different."
            return {
                "success": False,
                "failed_stage": "Airport Identification",
                "error": error,
                "execution_trace": _trace_entry("01 | Airport Identification", "FAILED", error, started),
            }

        summary = f"Resolved route to {origin_code} → {destination_code}."
        return {
            "origin_code": origin_code,
            "destination_code": destination_code,
            "origin_name": origin_result.get("name", origin_code),
            "destination_name": destination_result.get("name", destination_code),
            "success": True,
            "execution_trace": _trace_entry("01 | Airport Identification", "COMPLETED", summary, started),
        }
    except Exception as exc:
        logger.exception("Unexpected error in airport_node")
        error = f"Airport identification error: {exc}"
        return {
            "success": False,
            "failed_stage": "Airport Identification",
            "error": error,
            "execution_trace": _trace_entry("01 | Airport Identification", "FAILED", error, started),
        }


# =====================================================
# NODE 2: FLIGHT SEARCH (WITH TRANSIENT RETRY)
# =====================================================


def flight_search_node(state: dict[str, Any]) -> dict[str, Any]:
    """Search alternative flights with input validation and bounded transient retries."""
    started = time.perf_counter()
    logger.info("Executing flight_search_node.")

    departure_date = str(state.get("departure_date") or "").strip()
    try:
        datetime.strptime(departure_date, "%Y-%m-%d")
    except ValueError:
        error = "Invalid departure date format. Expected YYYY-MM-DD."
        return {
            "success": False,
            "failed_stage": "Flight Search",
            "error": error,
            "flight_result": {"success": False, "error": error},
            "flights": [],
            "search_attempts": 0,
            "execution_trace": _trace_entry("02 | Flight Search Agent", "FAILED", error, started),
        }

    max_attempts = max(1, int(state.get("max_search_retries", 2)))
    backoff_seconds = max(0.0, float(state.get("retry_backoff_seconds", 0.5)))

    result: dict[str, Any] = {"success": False, "error": "Flight search did not run."}
    attempts = 0

    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        try:
            result = search_flights(
                state["origin_code"],
                state["destination_code"],
                departure_date,
            )
        except Exception as exc:
            logger.exception("Exception during flight search attempt %d", attempt)
            result = {"success": False, "error": str(exc)}

        if result.get("success"):
            break

        err_msg = result.get("error", "")
        if attempt < max_attempts and _is_transient_search_error(err_msg):
            logger.warning(
                "Transient flight search error on attempt %d/%d (%s); retrying.",
                attempt,
                max_attempts,
                err_msg,
            )
            if backoff_seconds > 0:
                time.sleep(backoff_seconds)
            continue
        break

    if not result.get("success"):
        error = result.get("error", "Flight search failed.")
        return {
            "success": False,
            "failed_stage": "Flight Search",
            "error": error,
            "flight_result": result,
            "flights": [],
            "search_attempts": attempts,
            "execution_trace": _trace_entry(
                "02 | Flight Search Agent",
                "FAILED",
                f"Failed after {attempts} attempt(s): {error}",
                started,
            ),
        }

    flights = result.get("flights", [])
    if not flights:
        error = "No alternative flights found."
        return {
            "success": False,
            "failed_stage": "Flight Search",
            "error": error,
            "flight_result": result,
            "flights": [],
            "search_attempts": attempts,
            "execution_trace": _trace_entry("02 | Flight Search Agent", "FAILED", error, started),
        }

    summary = f"Retrieved {len(flights)} flight search result(s) in {attempts} attempt(s)."
    return {
        "flight_result": result,
        "flights": flights,
        "search_attempts": attempts,
        "success": True,
        "execution_trace": _trace_entry("02 | Flight Search Agent", "COMPLETED", summary, started),
    }


# =====================================================
# NODE 3: POLICY RETRIEVAL
# =====================================================


def policy_retrieval_node(state: dict[str, Any]) -> dict[str, Any]:
    """Retrieve supporting airline and government policy chunks via PolicyAgent."""
    started = time.perf_counter()
    logger.info("Executing policy_retrieval_node.")

    try:
        agent = get_policy_agent()
        disrupted_airline = state.get("disrupted_airline") or state.get("airline")
        disruption_type = state.get("disruption_type")

        questions = state.get("selected_policy_questions", [])
        if isinstance(questions, str):
            questions = [q.strip() for q in questions.splitlines() if q.strip()]

        if not questions:
            policy_question = state.get("policy_question", "")
            if isinstance(policy_question, str) and policy_question.strip():
                questions = [q.strip() for q in policy_question.splitlines() if q.strip()]

        questions = list(
            dict.fromkeys(q.strip() for q in questions if isinstance(q, str) and q.strip())
        )

        if not questions:
            policy_result = {
                "success": False,
                "question_results": [],
                "retrieved_policies": [],
                "error": "No policy questions were provided.",
                "verification_required": True,
                "official_verification_completed": False,
            }
            return {
                "policy_result": policy_result,
                "execution_trace": _trace_entry(
                    "03 | Policy Retrieval Agent",
                    "REVIEW",
                    "No policy questions provided; continuing with warning.",
                    started,
                ),
            }

        combined_result = agent.investigate_multiple_policies(
            questions,
            airline=disrupted_airline,
            disruption_type=disruption_type,
        )
        deduped = combined_result.get("retrieved_policies", [])
        any_success = bool(combined_result.get("success", False))

        trace_status = "COMPLETED" if any_success else "REVIEW"
        summary = (
            f"Retrieved {len(deduped)} unique policy excerpt(s) across {len(questions)} question(s); "
            "official verification still required."
        )
        return {
            "policy_result": combined_result,
            "execution_trace": _trace_entry("03 | Policy Retrieval Agent", trace_status, summary, started),
        }
    except Exception as exc:
        logger.exception("Error in policy_retrieval_node")
        return {
            "policy_result": {
                "success": False,
                "question_results": [],
                "retrieved_policies": [],
                "error": str(exc),
                "verification_required": True,
                "official_verification_completed": False,
            },
            "execution_trace": _trace_entry(
                "03 | Policy Retrieval Agent",
                "REVIEW",
                f"Policy retrieval encountered an error: {exc}",
                started,
            ),
        }


# =====================================================
# NODE 4: DECISION MAKING
# =====================================================


def decision_node(state: dict[str, Any]) -> dict[str, Any]:
    """Validate and rank alternative flights via DecisionAgent."""
    started = time.perf_counter()
    logger.info("Executing decision_node.")

    flights = state.get("flights", [])
    prechecked_flights: list[dict[str, Any]] = []
    rejected_flights: list[dict[str, Any]] = []

    for flight in flights:
        if not isinstance(flight, dict) or not str(flight.get("airline") or "").strip():
            rejected_flights.append({"flight": flight, "reason": "Missing airline"})
        else:
            prechecked_flights.append(flight)

    if not prechecked_flights:
        error = "No valid flights available for ranking."
        return {
            "success": False,
            "failed_stage": "Decision Making",
            "error": error,
            "ranked_flights": [],
            "rejected_flights": rejected_flights,
            "total_valid_flights": 0,
            "execution_trace": _trace_entry("04 | Decision Agent", "FAILED", error, started),
        }

    try:
        agent = get_decision_agent()
        selected_priorities = state.get(
            "selected_priorities",
            [state.get("priority", "Balanced Option")],
        )
        if isinstance(selected_priorities, str):
            selected_priorities = [selected_priorities]
        if not selected_priorities:
            selected_priorities = ["Balanced Option"]

        ranked_output = agent.rank_flights(
            prechecked_flights,
            selected_priorities=selected_priorities,
            preferences=state.get("passenger_preferences"),
            policy_result=state.get("policy_result"),
            custom_weights=state.get("custom_weights"),
        )

        successfully_ranked: list[dict[str, Any]] = []
        for item in ranked_output:
            if item.get("ranking_error"):
                rejected_flights.append({"flight": item, "reason": item["ranking_error"]})
                continue

            score = item.get("score")
            try:
                score_val = float(score)
                if not math.isfinite(score_val):
                    continue
                item["score"] = score_val
                successfully_ranked.append(item)
            except (TypeError, ValueError):
                continue

        if not successfully_ranked:
            error = "The Decision Agent could not rank any valid flights."
            return {
                "success": False,
                "failed_stage": "Decision Making",
                "error": error,
                "ranked_flights": [],
                "rejected_flights": rejected_flights,
                "total_valid_flights": 0,
                "selected_priorities": selected_priorities,
                "execution_trace": _trace_entry("04 | Decision Agent", "FAILED", error, started),
            }

        for rank, item in enumerate(successfully_ranked, start=1):
            item["rank"] = rank

        active_labels = successfully_ranked[0].get("priority", selected_priorities)
        summary = (
            f"Ranked {len(successfully_ranked)} valid flight(s) "
            f"(rejected {len(rejected_flights)}) using: {', '.join(active_labels)}."
        )
        return {
            "ranked_flights": successfully_ranked,
            "rejected_flights": rejected_flights,
            "total_valid_flights": len(successfully_ranked),
            "selected_priorities": selected_priorities,
            "success": True,
            "execution_trace": _trace_entry("04 | Decision Agent", "COMPLETED", summary, started),
        }
    except Exception as exc:
        logger.exception("Error in decision_node")
        error = str(exc)
        return {
            "success": False,
            "failed_stage": "Decision Making",
            "error": error,
            "ranked_flights": [],
            "rejected_flights": rejected_flights,
            "total_valid_flights": 0,
            "execution_trace": _trace_entry("04 | Decision Agent", "FAILED", error, started),
        }


# =====================================================
# NODE 5: RECOMMENDATION VALIDATION
# =====================================================


def validation_node(state: dict[str, Any]) -> dict[str, Any]:
    """Validate ranked flights, MCT/connections, policy evidence, and booking safeguards."""
    started = time.perf_counter()
    logger.info("Executing validation_node.")

    try:
        agent = get_validation_agent()
        result = agent.validate_recommendation(
            state.get("ranked_flights", []),
            state.get("policy_result", {}),
            mct_minutes=state.get("mct_minutes"),
            airport_mct=state.get("airport_mct"),
        )

        valid = bool(result.get("valid", False))
        status = result.get("status", "REVIEW REQUIRED")
        trace_status = (
            "FAILED"
            if status == "FAIL"
            else ("WARNING" if status == "WARNING" else ("COMPLETED" if status == "PASS" else "REVIEW"))
        )

        if not valid:
            error_msg = "; ".join(result.get("errors") or ["Validation failed."])
            return {
                "validation_result": result,
                "success": False,
                "failed_stage": "Recommendation Validation",
                "error": error_msg,
                "human_approval_required": True,
                "booking_authorized": False,
                "execution_trace": _trace_entry(
                    "05 | Validation Agent",
                    "FAILED",
                    f"Validation FAIL: {error_msg}",
                    started,
                ),
            }

        summary = (
            f"Validation status: {status}. "
            "Verify live inventory, fare rules, and rebooking eligibility before approval."
        )
        return {
            "validation_result": result,
            "success": True,
            "human_approval_required": True,
            "booking_authorized": False,
            "execution_trace": _trace_entry("05 | Validation Agent", trace_status, summary, started),
        }
    except Exception as exc:
        logger.exception("Error in validation_node")
        error = f"Validation error: {exc}"
        return {
            "validation_result": {
                "valid": False,
                "status": "FAIL",
                "errors": [error],
                "warnings": ["Human approval is required before booking."],
                "validated_flights": [],
                "human_approval_required": True,
                "booking_authorized": False,
            },
            "success": False,
            "failed_stage": "Recommendation Validation",
            "error": error,
            "human_approval_required": True,
            "booking_authorized": False,
            "execution_trace": _trace_entry("05 | Validation Agent", "FAILED", error, started),
        }


# =====================================================
# NODE 6: FINAL RECOVERY REPORT
# =====================================================


def report_node(state: dict[str, Any]) -> dict[str, Any]:
    """Assemble the final passenger recovery report and approval checkpoint state."""
    started = time.perf_counter()
    logger.info("Executing report_node.")

    ranked_flights = state.get("ranked_flights", [])
    policy_result = state.get("policy_result", {})
    validation_result = state.get("validation_result", {})

    selected_priorities = state.get(
        "selected_priorities",
        [state.get("priority", "Balanced Option")],
    )
    if isinstance(selected_priorities, str):
        selected_priorities = [selected_priorities]

    recommended_flight = ranked_flights[0] if ranked_flights else None

    policy_references = [
        {
            "question": policy.get("question", "Not specified"),
            "matched_questions": policy.get("matched_questions", []),
            "source": policy.get("source", "Unknown"),
            "section": policy.get("section", "Policy Section"),
            "chunk_id": policy.get("chunk_id", "N/A"),
            "similarity": policy.get("similarity", 0),
            "official_urls": policy.get("official_urls", []),
            "content": policy.get("content", ""),
        }
        for policy in policy_result.get("retrieved_policies", [])
    ]

    total_flights = len(state.get("flights", []))
    total_ranked = len(ranked_flights)
    total_rejected = len(state.get("rejected_flights", []))

    report_trace = _trace_entry(
        "06 | Recovery Report",
        "COMPLETED",
        "Prepared recovery recommendation, validation summary, and policy citations.",
        started,
    )
    full_trace = list(state.get("execution_trace") or []) + report_trace

    recovery_report = {
        "route": {
            "origin": state.get("origin_name"),
            "destination": state.get("destination_name"),
            "departure_date": state.get("departure_date"),
        },
        "priority": selected_priorities,
        "custom_weights_applied": bool(state.get("custom_weights")),
        "mct_minutes_configured": state.get("mct_minutes"),
        "search_attempts": state.get("search_attempts", 1),
        "flight_summary": {
            "total_flights_found": total_flights,
            "valid_flights": state.get("total_valid_flights", total_ranked),
            "rejected_flights": total_rejected,
            "ranked_flights": total_ranked,
        },
        "recommended_flight": recommended_flight,
        "alternative_flights": ranked_flights[1:],
        "selected_policy_questions": state.get("selected_policy_questions", []),
        "policy_question_results": policy_result.get("question_results", []),
        "policy_references": policy_references,
        "policy_citations": policy_result.get("citations", []),
        "policy_official_urls": policy_result.get("official_urls", []),
        "policy_missing_information": policy_result.get("missing_information", []),
        "policy_generated_explanation": policy_result.get("generated_explanation", ""),
        "policy_status": policy_result.get("success", False),
        "policy_verification_required": policy_result.get("verification_required", True),
        "validation": validation_result,
        "execution_trace": full_trace,
        "approval_status": state.get("approval_status", "pending"),
        "human_approval_required": True,
        "booking_authorized": False,
        "booking_status": "Not booked - awaiting human approval",
    }

    return {
        "recovery_report": recovery_report,
        "success": True,
        "approval_status": state.get("approval_status", "pending"),
        "human_approval_required": True,
        "booking_authorized": False,
        "execution_trace": report_trace,
    }
